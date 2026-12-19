import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

from easyread import latex_export as L
from easyread.store import Workspace


def paper(blocks, refs=(), **meta):
    return {"meta": {"title_en": "A Study", "title_zh": "Một nghiên cứu", "authors": "A. Author", "target": "vi", **meta},
            "blocks": blocks, "references": list(refs)}


class LatexExportTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def ws(self, data):
        (self.dir / "paper.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return Workspace(self.dir)

    def doc(self, blocks, mode="both", order="translation", safe=(), **kw):
        return L.latex_source(self.ws(paper(blocks, **kw)), mode, order, set(safe))[0]

    def test_inline_markdown_math_links_and_escaping(self):
        blocks = [{"id": "fig1", "type": "figure", "num": "1", "src": "", "caption_en": "F", "caption_zh": "H"},
                  {"id": "p1", "type": "para", "en": "x", "zh": "Giá 50% & **đậm** *nghiêng* $a_1^2$ [Hình 1](#fig:1) "
                   "[web](https://e.org/a%20b#c) [^2] `a_b` [Bảng 9](#tab:9) α≤β\u0002"}]
        tex = self.doc(blocks, mode="translation")
        self.assertIn(r"Giá 50\% \& \textbf{đậm} \emph{nghiêng} $a_1^2$ \hyperref[fig:1]{Hình 1}", tex)
        self.assertIn(r"\href{https://e.org/a\%20b\#c}{web}", tex)
        self.assertIn(r"\textsuperscript{2}", tex)
        self.assertIn(r"\texttt{a\_b}", tex)
        self.assertIn("Bảng 9 $α≤β$", tex)  # no such table: plain text; the symbols come from the math font
        self.assertNotIn("\u0002", tex)

    def test_modes_and_order(self):
        blocks = [{"id": "p1", "type": "para", "en": "Original text", "zh": "Bản dịch"}]
        both = self.doc(blocks)
        self.assertLess(both.index("Bản dịch"), both.index("Original text"))
        self.assertIn("\\begin{alttext}\nOriginal text", both)
        first = self.doc(blocks, order="original")
        self.assertLess(first.index("Original text"), first.index("Bản dịch"))
        self.assertNotIn("Original text", self.doc(blocks, mode="translation"))
        self.assertNotIn("Bản dịch", self.doc(blocks, mode="original"))
        untranslated = self.doc([{"id": "p1", "type": "para", "en": "Only English", "zh": ""}])
        self.assertEqual(untranslated.count("Only English"), 1)

    def test_equations_tables_lists_and_safe_blocks(self):
        blocks = [{"id": "eq1", "type": "math", "tex": "a &= b \\\\ c &= d", "tag": "2.1"},
                  {"id": "eq2", "type": "math", "tex": "\\begin{align} x \\end{align}"},
                  {"id": "t1", "type": "table", "num": "1", "head": [["k", "v"]], "rows": [["a_1", "x" * 50]], "align": "lc",
                   "caption_en": "Table 1.", "caption_zh": "Bảng 1."},
                  {"id": "l1", "type": "list", "ordered": True, "start": 3, "items": [{"en": "one", "zh": "một"}]}]
        tex = self.doc(blocks)
        self.assertIn(r"\begin{aligned}a &= b \\ c &= d\end{aligned} \tag{2.1}", tex)
        self.assertIn(r"\label{eq:2.1}", tex)
        self.assertIn("\n\\begin{align} x \\end{align}", tex)
        self.assertIn(r"\begin{tabularx}{\linewidth}{l>{\raggedright\arraybackslash}X}", tex)
        self.assertIn(r"a\_1 & " + "x" * 50, tex)
        self.assertIn(r"\begin{enumerate}[start=3]", tex)
        safe = self.doc(blocks, safe={"eq1"})
        self.assertIn(r"\texttt{a \&= b \textbackslash{}\textbackslash{} c \&= d}\hfill(2.1)", safe)

    def test_cells_headings_and_link_labels_stay_on_one_line(self):
        blocks = [{"id": "h", "type": "heading", "level": 2, "en": "x", "zh": "Mục $$a+b$$"},
                  {"id": "t", "type": "table", "head": [["[Plan] A", "B"]], "rows": [["```\nline 1\nline 2\n```", "$$x$$"]]}]
        tex = self.doc(blocks, mode="translation")
        self.assertIn(r"\subsection*{Mục $\displaystyle a+b$}", tex)
        self.assertIn(r"{}[Plan] A & B \\", tex)
        self.assertIn(r"\texttt{line 1 line 2} & $\displaystyle x$ \\", tex)
        self.assertNotIn("verbatim", tex)

    def test_layouts_set_size_spacing_and_margins(self):
        ws = self.ws(paper([{"id": "p", "type": "para", "en": "Hi", "zh": "Chào"}]))
        reading = L.latex_source(ws, "both")[0]
        self.assertIn(r"\documentclass[12pt,a4paper]{article}", reading)
        self.assertIn(r"\linespread{1.2}", reading)
        self.assertIn(r"\newcommand{\altstyle}{\color{black!60}}", reading)
        self.assertIn("right=6.5cm", L.latex_source(ws, "both", layout="notes")[0])
        compact = L.latex_source(ws, "both", layout="compact")[0]
        self.assertIn(r"\documentclass[11pt,a4paper]{article}", compact)
        self.assertIn(r"\small", compact)
        self.assertEqual(L.latex_source(ws, "both", layout="bogus")[0], reading)

    def test_references_can_be_left_out_keeping_the_appendix(self):
        p = paper([{"id": "r", "type": "references", "en": "References"},
                   {"id": "a", "type": "heading", "level": 1, "en": "Appendix", "zh": "Phụ lục"}])
        p["references"] = [{"id": "1", "text": "Smith. A cited work."}]
        ws = self.ws(p)
        self.assertIn("A cited work", L.latex_source(ws, "both")[0])
        without = L.latex_source(ws, "both", refs=False)[0]
        self.assertNotIn("A cited work", without)
        self.assertNotIn("References", without)
        self.assertIn("Phụ lục", without)

    def test_owner_maps_lines_to_blocks(self):
        ws = self.ws(paper([{"id": "p7", "type": "para", "en": "e", "zh": "Dòng"}]))
        tex, _, owner = L.latex_source(ws, "translation")
        self.assertEqual(owner[tex.split("\n").index("Dòng")], "p7")

    def test_tex_zip_has_source_and_png_figures(self):
        (self.dir / "figures").mkdir()
        Image.new("RGB", (20, 10), "red").save(self.dir / "figures" / "crop.webp", "WEBP")
        ws = self.ws(paper([{"id": "fig1", "type": "figure", "num": "1", "src": "figures/crop.webp",
                             "caption_en": "Figure 1.", "caption_zh": "Hình 1."}]))
        data, name = L.export(ws, "both", fmt="tex")
        self.assertEqual(name, "A Study (bilingual).zip")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(sorted(z.namelist()), ["figures/fig1.png", "paper.tex"])
            self.assertIn("figures/fig1.png", z.read("paper.tex").decode())

    def test_missing_engine_is_a_clear_error(self):
        ws = self.ws(paper([{"id": "p1", "type": "para", "en": "a", "zh": "b"}]))
        with mock.patch.object(L, "tectonic_path", return_value=None), self.assertRaises(L.ExportError):
            L.export(ws)

    def test_bundled_engine_is_found_next_to_the_frozen_backend(self):
        name = "tectonic.exe" if sys.platform == "win32" else "tectonic"
        exe = self.dir / "backend" / "easyread-backend" / "easyread-backend"
        exe.parent.mkdir(parents=True)
        (self.dir / "backend" / "tools").mkdir()
        (self.dir / "backend" / "tools" / name).write_text("")
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(exe)):
            self.assertEqual(Path(L.tectonic_path()), (self.dir / "backend" / "tools" / name).resolve())

    @unittest.skipUnless(L.tectonic_path(), "tectonic not installed")
    def test_compiles_and_retypesets_a_broken_formula(self):
        ws = self.ws(paper([{"id": "h1", "type": "heading", "level": 1, "num": "1", "en": "Intro", "zh": "Mở đầu"},
                            {"id": "p1", "type": "para", "en": "Text $x^2$.", "zh": "Văn bản tiếng Việt $x^2$."},
                            {"id": "bad", "type": "math", "tex": "\\undefinedmacro{x}", "tag": "1"},
                            {"id": "refs", "type": "references", "en": "References", "zh": ""}],
                           refs=[{"id": "1", "text": "Doe J. 2020 A paper."}]))
        calls = []
        real = L._compile

        def spy(*a):
            out = real(*a)
            calls.append(out[1])
            return out

        with mock.patch.object(L, "_compile", spy):
            data, name = L.export(ws, "both", timeout=300)
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertEqual(name, "A Study (bilingual).pdf")
        self.assertTrue(calls[0])        # the undefined macro fails first
        self.assertEqual(calls[-1], [])  # and is typeset as plain text on the next pass


if __name__ == "__main__":
    unittest.main()
