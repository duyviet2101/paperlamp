import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from easyread.jobs import Jobs
from easyread.library import Library
from easyread.store import Workspace, write_json_atomic


class StopWorker(Exception):
    pass


class JobsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = Library(Path(self.tmp.name))
        root = self.lib.root / "paper0001"
        root.mkdir()
        self.ws = Workspace(root)
        write_json_atomic(self.ws.paper_path, {"meta": {"pages": [{"n": 1}], "page_count": 1}})
        with patch("easyread.jobs.threading.Thread.start"):
            self.jobs = Jobs(self.lib)

    def drain(self, small=False):
        queue = self.jobs.small if small else self.jobs.bulk
        get = queue.get

        def next_job():
            if queue.empty():
                raise StopWorker()
            return get()
        with patch.object(queue, "get", side_effect=next_job), self.assertRaises(StopWorker):
            (self.jobs._small_loop if small else self.jobs._bulk_loop)()

    def test_duplicate_enqueue_preserves_queued_and_running_task(self):
        self.jobs.enqueue(self.ws, pages=[1])
        for state in ("queued", "running"):
            self.jobs._write(self.ws, state=state, message="original")
            before = self.ws.load("job")
            with self.assertRaisesRegex(ValueError, r"tác vụ đang chờ hoặc đang chạy|已有任务"):
                self.jobs.enqueue(self.ws, pages=[2])
            self.assertEqual(self.ws.load("job"), before)
            self.assertEqual(self.jobs.bulk.qsize(), 1)

    def test_worker_marks_running_before_starting_work(self):
        self.jobs.enqueue(self.ws, pages=[1])

        def run(ws, job, cancel):
            self.assertEqual(ws.load("job")["state"], "running")
            with self.assertRaises(ValueError):
                self.jobs.enqueue(ws, pages=[2])
            self.jobs._write(ws, state="done")
        with patch.object(self.jobs, "_run_bulk", side_effect=run):
            self.drain()
        self.assertEqual(self.ws.load("job")["state"], "done")
        self.assertNotIn(self.ws.id, self.jobs.cancels)

    def test_cancel_during_preparation_is_not_reported_done(self):
        write_json_atomic(self.ws.paper_path, {"meta": {}})
        self.jobs.enqueue(self.ws, translate_after=False)
        with patch("easyread.jobs.config.load", return_value={"engine": "none"}), \
                patch("easyread.jobs.translate.prepare", side_effect=lambda ws: self.jobs.cancel(ws.id)):
            self.drain()
        self.assertEqual(self.ws.load("job")["state"], "cancelled")

    def test_cancelled_queue_entry_is_skipped_and_can_be_retried(self):
        self.jobs.enqueue(self.ws, translate_after=False)
        self.jobs.cancel(self.ws.id)
        with patch.object(self.jobs, "_run_bulk") as run:
            self.drain()
        run.assert_not_called()
        self.jobs.enqueue(self.ws, translate_after=False)
        with patch.object(self.jobs, "_run_bulk", side_effect=lambda ws, job, ev: self.jobs._write(ws, state="done")) as run:
            self.drain()
        run.assert_called_once()

    def test_resume_finishes_before_workers_start(self):
        write_json_atomic(self.ws.root / "job.json", {"state": "running", "pages": [1]})
        states = []
        with patch("easyread.jobs.threading.Thread.start", side_effect=lambda: states.append(self.ws.load("job")["state"])):
            resumed = Jobs(self.lib)
        self.assertEqual(states, ["queued", "queued"])
        self.assertEqual(resumed.bulk.qsize(), 1)

    def test_restart_keeps_queue_order_with_the_interrupted_paper_first(self):
        saved = {"paper0001": ("queued", "03"), "paper0002": ("running", "09"), "paper0003": ("queued", "01"),
                 "paper0004": ("done", "00"), "paper0005": ("queued", "02")}
        for pid, (state, second) in saved.items():
            root = self.lib.root / pid
            root.mkdir(exist_ok=True)
            write_json_atomic(root / "paper.json", {"meta": {"pages": [{"n": 1}]}})
            write_json_atomic(root / "job.json", {"state": state, "updated": f"2026-01-01T00:00:{second}.000+00:00"})
        expected = ["paper0002", "paper0003", "paper0005", "paper0001"]
        times = iter(f"2026-01-02T00:00:{n:02d}.000+00:00" for n in range(60))
        for _ in range(2):  # a second restart must not shuffle the queue either
            with patch("easyread.jobs.threading.Thread.start"), patch("easyread.jobs.now_iso", side_effect=lambda: next(times)):
                resumed = Jobs(self.lib)
            self.assertEqual(list(resumed.bulk.queue), expected)
        self.assertEqual(Workspace(self.lib.root / "paper0004").load("job")["state"], "done")

    def test_small_job_ids_are_unique_with_frozen_clock(self):
        with patch("time.time", return_value=1):
            ids = {self.jobs.submit_small("answer", self.ws.id, note="n1")["id"] for _ in range(10)}
        self.assertEqual(len(ids), 10)

    def test_retry_button_and_restart_schedule_only_saved_boundary_sentence(self):
        from easyread import translate_api
        from easyread.sentence_repair import PendingSentence
        write_json_atomic(self.ws.paper_path, {"meta": {"pages": [{"n": 1}, {"n": 2}]}, "blocks": [],
                          "translation": {"done_pages": [1, 2], "boundary_pending": [2]}})
        self.jobs.enqueue(self.ws)
        with patch("easyread.jobs.config.load", return_value={"engine": "codex"}), \
                patch("easyread.jobs.translate.translate_pages", side_effect=[{2: PendingSentence("quota")}, {}]) as run:
            self.drain()
            self.assertEqual(self.ws.load("job")["boundary_failed"], [2])
            translate_api.enqueue(self.jobs, self.ws, {"failed": True})
            self.jobs.bulk.get_nowait()
            self.jobs._write(self.ws, state="running")
            self.jobs._resume()
            self.drain()
        self.assertEqual([(c.args[2], c.kwargs) for c in run.call_args_list], [([], {"repair_only": [2]})] * 2)
        self.assertEqual(self.ws.load("job")["state"], "done")

    def test_explicit_job_restart_does_not_retranslate_checkpointed_pages(self):
        from easyread.paperdata import merge_blocks

        write_json_atomic(self.ws.paper_path, {"meta": {"pages": [{"n": 1}, {"n": 2}]}, "blocks": [],
                          "translation": {"done_pages": [1], "page_revisions": {"1": 1}}})
        self.jobs.enqueue(self.ws, pages=[1, 2])
        self.jobs.bulk.get_nowait()
        self.jobs._write(self.ws, state="running")
        merge_blocks(self.ws, {"blocks": []}, done=[1, 2], check_boundaries=True)
        self.jobs._resume()
        with patch("easyread.jobs.config.load", return_value={"engine": "codex"}), \
                patch("easyread.jobs.translate.translate_pages", return_value={}) as run:
            self.drain()
        self.assertEqual(run.call_args.args[2], [])
        self.assertEqual(run.call_args.kwargs, {"repair_only": [2]})

    def test_removed_paper_does_not_leave_small_job_queued_forever(self):
        job = self.jobs.submit_small("answer", self.ws.id, note="n1")
        self.lib.trash(self.ws.id)
        self.drain(small=True)
        self.assertEqual(self.jobs.small_status()[0]["state"], "error")
        self.assertRegex(job["message"], r"đã bị xóa|已移除")
