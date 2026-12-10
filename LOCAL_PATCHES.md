# PaperLamp patches (branch `main`)

PaperLamp (`origin` = duyviet2101/paperlamp) tracks `upstream/main` (YuriyLin/PaperRead) and keeps its own commits on top.
Upstream is merged, not rebased, because `main` is published.
Update, rebuild and reinstall the desktop app with:

```bash
scripts/local-update.sh
```

If the merge stops on a conflict, resolve the files, `git add` them, then run `scripts/local-update.sh --continue`.
A tag `local-backup-<time>` marks the state before each update, and `git merge --abort` undoes a half-finished one.
`README.md` is PaperLamp's own Vietnamese README; on a conflict keep ours. Push with `git push origin main`.

## What the patches change

1. **API chat can open the paper by itself** (`easyread/chat_tools.py`, `openai_api.stream_tools`, `chat.stream`).
   OpenAI-compatible `/chat/completions` models get four tools, used only when the model decides it needs them
   (like Claude Code's Read): `read_paper`, `search_paper`, `view_page` (original PDF page, optional zoom region)
   and `read_notes`. Images are sent as a user message right after the tool result, because relays such as
   9router turn image parts inside `role=tool` into base64 text. Tool results live only inside one answer.
   Endpoints that reject `tools` fall back to the plain stream. Test: `tests/test_chat_tools.py`.
2. **Vietnamese translation target** (`vi` in `langs.TARGETS`, `PR.TARGETS` in `web/js/common/util.js`,
   mind-map guide in `research_v2.py`).
3. **AI-generated content follows the language** (`langs.output_lang`, `output_name`, `language_footer`):
   a translated paper uses its translation language, otherwise the interface language. Applied to the mind map,
   deep analysis, research comparison, candidate summaries, reading path, relation notes, note helper and smart
   annotations. Upstream hard-codes Traditional Chinese in several of these prompts.
4. **Full English interface**: about 90 missing English strings added to `web/i18n/en.json` (mostly the Research
   workspace and deep analysis), a few concatenated Chinese strings wrapped in `PR.t`, English punctuation in
   exported notes, and the desktop splash screen / error dialogs follow the saved interface language
   (`electron/main.cjs`, upstream forces Chinese).
5. **Features ported from EasyRead** (Edwardxlai/easyread, the original project PaperRead forked from):
   selection translation + pronunciation, streamed translation requests with recovery, additional translation
   instructions, Ctrl/Cmd + wheel font size, citation navigation/import, footnote-return and bibliography fixes.
   The full list, what is already in PaperRead, and what does not apply is in `docs/easyread-sync.md`.
   Since PaperRead 1.5.4 the Settings field for translation preferences is upstream's `custom_prompt`; the ported
   `translation_extra` field (EasyRead #89) is no longer shown, but `instructions.apply` still honours a saved value.
6. **Tooling**: `scripts/local_i18n_scan.py` finds Chinese UI strings the upstream checker misses
   (it skips `easyread/research/`, `web/src/` and `i18n-ok` / `i18n-dom` lines); `scripts/local-update.sh`; `scripts/local_port_easyread.py <commit>` applies an EasyRead commit with path mapping
   and a three-way merge; `scripts/local_port_strings.py` copies English strings for ported code from EasyRead.

7. **Source update notice** (`electron/local-sync-check.cjs`, test `tests/test_local_sync_check.cjs`). On each launch
   the app asks GitHub's compare API whether `YuriyLin/PaperRead` main has commits after the build's merge-base and
   whether `Edwardxlai/easyread` main has commits after the `synced-through` marker, and shows an info dialog listing
   them (OK button only; nothing is downloaded). `local-update.sh` writes those two marks to `electron/local-sync.json`
   (excluded from git) before building. The notice repeats until a rebuild moves the marks, so EasyRead commits that
   do not apply must still be recorded in the ledger and the marker moved past them. Offline or API errors show nothing.

8. **More typefaces** (`panels.js`, `settings-tabs.js`, `reader.css`, `reading-language.css`): Times New Roman, Georgia and Baskerville next
   to Serif / Sans-serif in the Aa panel and Settings > Reading. `body.font-<name>` points `--serif-en` and
   `--serif-zh` at that font, so the original, the translation and references all use it (CJK falls back to the
   usual serif). All three are macOS system fonts with full Vietnamese; Charter (the default Serif here) is not.

9. **Selection translation model and context** (`selection.py`, `chat_models.selection_id`, `settings_api`,
   `settings-chat.js`). A model card can be marked "Selection translation" (`chat.selection`; empty or a deleted card
   means the Ask AI default), so a cheaper model can explain selections. The prompt also carries the paper title and
   the glossary entries whose English term occurs in the selection or its paragraph. Test: `tests/test_selection_translate.py`.
10. **Author-year bibliographies** (`render.js` `refHtml`, `reader.css`, `reader-panels.css`). Entries without a
   numeric label get class `plain`; the `.refs li.plain` hanging-indent rule from EasyRead `053f727` was missing, so
   the text sat in the 2.6em label column (one word per line). Entries now render their Markdown (italics, bold,
   `[url](url)`) and bare URLs, and the citation tools under an entry reset the hanging indent.
11. **PaperLamp name** (`package.json` build identity `io.github.duyviet2101.paperlamp`, `electron/main.cjs`,
   `startup-feedback.cjs`, `config.py`, `cloudlib_detect.py`, `updates.py`, `i18n.js`, a few titles in `tabs.js`,
   `main.js`, `help.js`, `update.js`). Data: an existing `~/PaperRead` (and Electron `userData` PaperRead) stays in
   use, nothing is moved; new installs use `~/PaperLamp` (`config._USER_HOME` and `main.cjs brandDir()` must agree).
   Sync-folder libraries keep an existing `PaperRead/` subfolder, otherwise use `PaperLamp/`. Updates are checked
   against `duyviet2101/paperlamp` releases (the cached answer is tied to its repository). UI strings and the
   dictionaries are not edited: `i18n.js` replaces "PaperRead" with "PaperLamp" in translated text and page titles.
   The backend's "PaperRead 已啟動" launch line, the `paperread`/`easyread` link schemes and the icon are unchanged.
   `local-update.sh` installs `/Applications/PaperLamp.app` and moves an old `/Applications/PaperRead.app` to Trash.
   Tests: `tests/test_updates.py` (PaperLampRepoTest), the cloud-folder tests.
    Logo: the origami lamp icon replaces PaperRead's in place (same file names, so upstream references keep working):
    `electron/assets/{icon.png,icon.ico,paperread.ico}`, `easyread/web/{paperread-mark.png,icon.ico}`, README logo
    `docs/images/paperlamp-logo.png`; the header shows Paper**Lamp** and the mark is no longer inverted in dark mode.
12. **Vietnamese interface (vi)**: automatic locale detection, Vietnamese AI replies for untranslated papers,
   and localized online and offline interfaces. Backend: `easyread/{i18n,langs,translate,build,server}.py` and
   `easyread/research/deep_analysis.py`. Frontend: `web/i18n/{en,vi}.json`, `web/css/{base,reading-language}.css`,
   `web/js/common/{i18n,lang-toggle,research-task-monitor,settings-tabs,usage,util}.js`,
   `web/js/library/import.js`, `web/js/reader/{notespanel,panels}.js`, and `web/js/research/workspace.js`.
   Tests: `tests/test_i18n.py` and `tests/test_i18n.cjs`. After each upstream merge, add Vietnamese translations
   for new keys. `scripts/local_i18n_scan.py` reports missing entries.

## Receiving updates from both repositories

- **PaperRead (`upstream`)**: `scripts/local-update.sh` merges `upstream/main` into `main`.
- **EasyRead**: the same script fetches it and lists the commits after the marker in `docs/easyread-sync.md`.
  For each useful one: `.venv/bin/python scripts/local_port_easyread.py <commit>` (add `--check` first), resolve
  conflicts (keep PaperRead's design where it differs), `scripts/local_port_strings.py`, run tests, commit with
  "(port EasyRead <sha>)" in the message, add a row to the ledger and move the marker. Then
  `scripts/local-update.sh --build`.

## After an upstream update

- `local-update.sh` runs the unit tests, the upstream i18n check and `local_i18n_scan.py`. When the scan lists new
  strings, add English for them to `easyread/web/i18n/en.json`, commit, then run `scripts/local-update.sh --build`.
- If upstream adds a new prompt that says 繁體中文, route it through `langs.output_name(langs.output_lang(meta))`
  the same way as `research_v2._out_lang()`.
- The note editor bundle (`web/vendor/…`, source `web/src/`) is prebuilt upstream; `npm run build:editor` currently
  fails upstream, so the script does not rebuild it.
