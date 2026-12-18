# EasyRead → PaperRead sync ledger

PaperRead forked from EasyRead (Edwardxlai/easyread) at `1fef04f` (EasyRead 1.3.1, 2026-10-04). Afterwards
EasyRead moved its modules into sub-packages, so the histories cannot be merged; changes are ported commit by
commit with `scripts/local_port_easyread.py` (path-mapped three-way merge) or by hand.

<!-- synced-through: 16dc142 -->
**Reviewed through:** EasyRead `ce72c83` (through 2026-12-07). `scripts/local-update.sh` lists EasyRead commits
after this marker; review them, port what is useful, then move the marker.

## Ported locally (branch `local/vi-en-tools`)

| EasyRead | What | Local commit message starts with |
|---|---|---|
| #117 `4396542` (+ later fixes) | Selection translation with US/UK IPA and local speech; answers in the paper's translation language | `feat(reader): selection translation` |
| #88 `b7b03b2` | Streamed translation requests, one retry for a dropped stream, non-stream fallback, 524 retry | `feat(api): stream translation requests` |
| #147 `98d17e2` | Ignore malformed glossary entries in prompts (PaperRead already validated merges) | `fix(glossary)` |
| #89/#99 `81ad94a` | "Additional translation instructions" setting (prompt-style editor not ported) | `feat(translate): additional translation instructions` |
| `18e3e5e` reading-wheel.js | Ctrl/Cmd + wheel changes the reading font size | `feat(reader): Ctrl/Cmd + wheel` |
| #131 `636948b`, `bf8b300`, `112c68a` | Citations drawer, citation tree, import cited paper, return link to the exact spot | `feat(reader): citation navigation` |
| `0e9c6b4` | Footnote-origin jump returns, table-note and cross-page paragraph prompt rules, SQL line recovery | `fix: footnote returns` |
| `65271ae`, `851c266` | Sentence boundary after emphasis; in-paper links stay in the tab | `fix: sentence boundary` |
| `155896c` | Bibliography entries keep page order across batches | `fix(translate): keep bibliography entries` |
| `108e3f0` | Preserve literal backslashes in offline HTML titles | `fix(export): preserve literal backslashes in HTML titles` |
| `8ba4d83` | Use a valid `EASYREAD_TARGET` as the default translation language when no target is saved | `feat(config): support EASYREAD_TARGET` |
| `2891f6b` | Follow system theme changes in desktop tab iframes | `fix(desktop): follow system theme in tab iframes` |
| `dead9f6`, `1b6e01e` | Queue at least 64 HTTP connections and preserve larger Python defaults | `fix(server): increase HTTP listen backlog` |
| `172e7bf`, `f8de234`, `c73e761`, `dc49cea`, `4375db0`, `14a7167`, `ad9d175`, `334f8e0` | Cross-page checks and boundary sentence repair. Uses the final save-first flow with review notes for ambiguous structure. Keeps PaperRead's existing figure, reference, listing, and output-limit handling. Skips checks at edges touching MinerU-generated structure. | `fix(translate): cross-page sentence repair` |
| `8cc5167`, `e0c47bf` | Confirm cited-paper imports, try the bibliography URL then a verified title match, and optionally translate with MinerU Cloud consent. Simplifies citation and library actions. | `feat(reader): one-click cited-paper import` |

## Batch 4

| EasyRead | Status | Scope |
|---|---|---|
| `09c892e` | Ported | Built markdown-it with the local editor script and wired it into chat and notes. Preserved PaperLamp bibliography rendering and prompt preferences. Markdown image syntax does not load remote images. |
| `a062151` | Ported | Chapter-numbered equations link to indexed equations in prose. |
| `037043e` | Partially ported | Both PDF and text center on the matching passage. EasyRead's native webpage reader has no PaperLamp counterpart. |
| `1571233` | Partially ported | PDF follow tracks scrolling within a passage. Library zoom, model discovery and smart filing belong to other batches. |
| `ee292b9` | Ported | PDF follow frames the full highlight when it fits and tracks reading progress through taller regions. |
| `d3db5e0` | Partially ported | Figure PNG and structured-table TSV copy/save use PaperLamp's crops, table data and existing desktop save bridge. Figure and table placeholders lack exportable pixels or cells. Desktop zoom uses the window-state file. Movable sidebar, version bump and release notes were skipped. |
| `3c9f990` | Partially ported | Long server-hosted papers load incrementally on open. The bundled Windows backend changes in `scripts/build_backend.py` are deferred. |

## Batch 5

| EasyRead | Status | Scope |
|---|---|---|
| `4411215` | Partially ported | Focused Ask AI context and optional filename display titles for PDF and folder imports. Uses the existing import dialogs and keeps Zotero sync behavior. Preview and settings restyles, reader dock changes, and extra CLI wiring were skipped. |
| `a0f7191` | Ported in net state | Saved personal templates, API validation and historical template names. The initial create-only menu was superseded by `79dfb69`. |
| `83d3054` | Reviewed in net state | The reverted Settings-based answer prompt editor was excluded. Reader templates follow `79dfb69`. |
| `79dfb69` | Ported | Reader template menu and manager with create, edit and delete. PaperLamp keeps its language-aware built-in modes and prompt preferences. |
| `3b34468` | Ported | Inspect built-in instructions for the current paper and copy them into a personal template. |
| `761ed6f` | Ported | Standard answers lead with the reader's question and ground claims in paper evidence. |
| `9da04a0` | Ported | Separate literal translation keys for the new and edit template titles. |
| `c273bb2` | Ported | Codex can inspect the current paper and extracted text with read-only commands. Uses PaperLamp's existing read-only sandbox and leaves OpenAI-compatible tools in place. |
| `1571233` | Partially ported | Codex model catalog refresh, cached fallback, and Settings labels. Batch 4 covered continuous PDF follow. Library zoom and smart filing were outside this batch. |
| `676e147` | Partially ported | Cited library search with an incremental passage index and a control in the existing library UI. Reader pane redesign, release changes, and maintenance tooling were outside scope. |
| `700a3a0` | Partially ported | Reader paper picker, cross-paper evidence, and citations stored with each answer. Reuses PaperLamp's reader links, API stream, and attachment handling. Fonts, folder watching, and smart filing were outside scope. |

## Batch 6

| EasyRead | Status | Scope |
|---|---|---|
| `3455a4e` | Ported | Import static non-PDF web articles into archived HTML snapshots (`easyread/weblog/`), scriptless iframe reader (`webpage.js`), highlights/notes/selection translate/export, translation wired to PaperLamp's `langs`, `instructions.apply`, `custom_prompt` and glossary without PDF boundary repair, and `bs4` bundled in `build_backend.py`. Preserves PaperLamp PDF/arXiv/DOI/cited-paper import paths. |
| `cccbb0b` | Ported | Web covers generated atomically on import (`weblog/cover.py`) with separate backfill (`weblog/backfill_covers.py`); library listing stays write-free. |
| `f482f8e` | Ported | Offline web annotation tests when external image/stylesheet archival fails (`tests/weblog/test_offline_assets.py`, `tests/e2e_web_offline.py`). |
| `2c6b07a` | Ported | UTF-8 read in offline HTML export regression checks. |
| `dacf3e1` | Ported | `PR.webMathHtml` in `markup.js` renders inline and display math in web snapshots while leaving Markdown/HTML inert. |
| `1265aa7` | Ported | KaTeX rendering in `webpage.js` frame and legacy `$TeX$` highlight matching in `anchor.js`. |
| `f32a11a` | Ported | Web formula parser test in `tests/test_markup.cjs`. |
| `7842ee5` | Ported | Browser e2e tests `tests/e2e_web.py` and `tests/e2e_web_math.py`, adapted to skip cleanly when Playwright is not installed. |
| `0fa3f6b` | Ported | Hugging Face Space share links resolve the hosted `.static.hf.space` iframe while keeping the share URL as source metadata. |
| `4814af4` | Deferred (CI) | PaperLamp's `.github/workflows/test.yml` does not install Playwright browsers, so the offline Playwright CI job is deferred; reader dock labels were already localized and OpenCode runtime is not used. |

## Batch 7

| EasyRead | Status | Scope |
|---|---|---|
| `700a3a0` | Partially ported (filing) | AI category suggestions (`category_suggestions.py`, `category-review.js`, `/api/p/<id>/suggest-categories`, `/api/p/<id>/review-categories`, `category_suggestions` feature toggle, `ai_indexed` & `category_review` item fields, post-translation hook). Chat sources were ported in Batch 5; fonts and watched folders remain outside this batch. |
| `83758aa` | Ported | Criteria-based screening endpoint (`category_match.py`, `/api/p/<id>/match-category`) with verbatim original-text quote verification and atomic `add_category` patch in `store.py`. |
| `df6d80a` | Ported | Durable similar-paper screening and smart filing (`similar_papers.py`, `similar_tasks.py`, `/api/library/similar*`, `category-picker.js`, `category-match.js`, `#categoryMatch` dialog, library toolbar/sidebar/detail entries). |
| `1571233` | Partially ported (smart filing) | On-demand `/api/library/similar/recommend` folder name suggestion and category picker refinements. PDF follow and Codex catalog were ported in Batches 4–5; library zoom stays outside this batch. |
| `ff7bec6` | Ported | Lightweight detail category chips with tag/folder icon distinction, `添加分类` menu trigger, and unified category wording in `category-match.js` (linked-folder icons completed in Batch 8). |
| `869f302` | Ported | Language-neutral `"+ "` prefix for creating a new category in `category-picker.js`. |

### Batch 8: Watched folders (`port/easyread-batch8`)

| Commit | Status | Notes |
| --- | --- | --- |
| `b922226` | Partially ported (watched folders) | Persistent `FolderWatch` (`bulk/folder_files.py`, `bulk/folder_watch.py`), `/api/library/project-folder`, `/api/migrate/watch`, `GET /api/library` `projects`, and `project-folders.js`. EasyRead library font-size slider stays outside this port (PaperLamp uses desktop zoom). |
| `245b827` | Ported | Separate project scan state (`scanning` / `error` / `ready`) in `FolderWatch.projects()` and progress/error status display in `library/app.js`. |
| `1c5b1e4` | Ported | Manage linked local folders and auto-translate directly inside library categories (`project-folders.js`, `sidebar.js`, `categories.js`). |
| `1d72318` | Ported | Unified category settings dialog (`#folderDlg`), `#folderStatusBtn` status pill, auto-translate on join (`/api/p/<id>/item`, `/api/import`, `/api/import-url`, `/api/library/similar/file`), and `/api/library/project-category` cascade. Preserved PaperLamp's multi-level category tree, archived view, custom statuses, and Zotero sync. |
| `5bc6e39` | Ported | First-level subfolder auto-sync (`_project_category`, `_project_subcategories`, `folder_files.first_level_dirs`), rename/delete cascade, and linked-folder vs tag icon distinction (`L.catIcon`). |

## Already in PaperRead (ported upstream by YuriyLin, possibly in a different form)

#144 bold/italic + internal links (`emphasis.py`, `xrefs.py`), #92 math delimiter checks, #97 PDF text selection,
#98 chat image paste, #102 blank pages / footnotes, #105 PDF reading position, #70 reading position, #74 linked
local PDFs, #94 LaTeX titles, #142 fullscreen paper notes, #113 rich-text notes + markmap, #150 API completion
diagnostics, `bdefbcd` JSON read retry, `053f727` author-year cite labels (its `.refs li.plain` CSS was added locally, LOCAL_PATCHES 10), `5673123` internal references,
tabs, figure zoom, chat file attachments, AI answer Markdown export, Zotero / folder import.
In `3cd21f5..ce72c83`: `6b4e542`, `d9c38b1`, `42344e5`, `eb6b275` (formula/listing/table-indentation/truncation recovery in PaperRead 1.5.4) and `b5382e5` (unified sidebar section).
In `ce72c83..16dc142`: `f453fe0` (figure crops), `55e3e26` (atomic-write temp names), `9ce4c64` (update check fallback), `e9f72fb` (dock tab events).

## Not applicable by design

Earlier PaperRead releases used placeholders for figures and tables. PaperRead 1.5.4 has figure crops and
structured tables with notes, including a manual recrop workflow. EasyRead-specific translated figure
features (#120, #122 and the figure-text toggle from #104) and image notes (#127) remain outside this port.
In `ce72c83..16dc142`: EPUB export (`1787abe`, `8a1edf4`; declined), Korean UI (`d8811ab`, `37a726c`), `1b8a8df` and `dc89e67` (Windows data-dir migration and read-only continuation, which PaperLamp does not have), release and merge commits.
In `3cd21f5..ce72c83`: OpenCode/release/changelog/issue-form/CODEOWNERS/reverted or EasyRead-specific UI commits (`427e3d1`, `50e0fff`, `56526fa`, `e7cd684`, `f91559b`, `38d9849`, `ca73736`, `23b44d5`, `b8f1e95`, `5b6e216`, `f24b74e`, `ff9dcf9`, `b6da229`, `40b1dd7`, `83d3054`, `49d3683`, `d5d4fa6`, `0d0ddd3`, `3e9854a`, `267b717`, `7aacb98`, `2314503`, `66b24d5`, `7828ad1`, `456c5aa`, `2bed686`, `2422816`, `210e680`, `9cef7d8`, `7a0946e`, `81f0053`, `7a27682`, `2f7ecc3`, `361b0b4`, `03e5509`).

## Skipped (could be ported later)

- #123 BabelDOC translated PDF export (needs BabelDOC installed; Chinese-oriented).
- #109–#111 PDF preparation in a separate process with memory limits.
- Extra local CLIs: OpenCode, ZCode, Qoder, CodeBuddy, Grok Build, Cursor (not used here; 9router API instead).
- `85e93ea` XMind image proportions / quoted formulas (touches the prebuilt note-editor bundle, which differs).
- 1.4.5 prompt-style editor and per-import extra instructions.
- `31857e1` usage accounting after page confirmation.
- `2f4f4f2`, `186a74b`: Electron interactive web-article archive/reader (static snapshots in `weblog/` cover web articles).
- `d6cbb3d`, `537c8de`: inline editable Aa slider UI (PaperLamp keeps its own reader panel and zoom controls).
- `3c9f990` Windows PyInstaller `onedir` change (deferred — no Windows build environment).
- `d2a6cbb` + `556e86b` (#221): rich formula input in Ask AI and quoting AI answers. Depends on EasyRead's reworked selection pipeline (`math-marks.js`, `highlight-ranges.js`, `selection-text.js`, quote content in `anchor.js`), which PaperLamp's anchor.js and chat.js have diverged from (16 conflict hunks).
