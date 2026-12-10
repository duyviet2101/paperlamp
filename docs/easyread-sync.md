# EasyRead → PaperRead sync ledger

PaperRead forked from EasyRead (Edwardxlai/easyread) at `1fef04f` (EasyRead 1.3.1, 2026-10-04). Afterwards
EasyRead moved its modules into sub-packages, so the histories cannot be merged; changes are ported commit by
commit with `scripts/local_port_easyread.py` (path-mapped three-way merge) or by hand.

<!-- synced-through: 3cd21f5 -->
**Reviewed through:** EasyRead `3cd21f5` (v1.4.7, 2026-11-07). `scripts/local-update.sh` lists EasyRead commits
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

## Already in PaperRead (ported upstream by YuriyLin, possibly in a different form)

#144 bold/italic + internal links (`emphasis.py`, `xrefs.py`), #92 math delimiter checks, #97 PDF text selection,
#98 chat image paste, #102 blank pages / footnotes, #105 PDF reading position, #70 reading position, #74 linked
local PDFs, #94 LaTeX titles, #142 fullscreen paper notes, #113 rich-text notes + markmap, #150 API completion
diagnostics, `bdefbcd` JSON read retry, `053f727` author-year cite labels (its `.refs li.plain` CSS was added locally, LOCAL_PATCHES 10), `5673123` internal references,
tabs, figure zoom, chat file attachments, AI answer Markdown export, Zotero / folder import.

## Not applicable by design

PaperRead keeps figures and tables as placeholders that open the original PDF page (no crops, no rebuilt tables),
so these do not apply: #120 translated figures, #122 drop replaced crops, #104 manual recrop and figure-text
toggle, table notes under rebuilt tables (`0e9c6b4` render part), #127 image notes.

## Skipped (could be ported later)

- #123 BabelDOC translated PDF export (needs BabelDOC installed; Chinese-oriented).
- #109–#111 PDF preparation in a separate process with memory limits.
- Extra local CLIs: OpenCode, ZCode, Qoder, CodeBuddy, Grok Build, Cursor (not used here; 9router API instead).
- `85e93ea` XMind image proportions / quoted formulas (touches the prebuilt note-editor bundle, which differs).
- 1.4.5 prompt-style editor and per-import extra instructions.
- `31857e1` usage accounting after page confirmation.
