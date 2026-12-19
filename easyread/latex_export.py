"""Typeset a translated paper as a LaTeX PDF (bilingual, translation only or original only).

The paper's blocks (paper.json) become a XeLaTeX document: headings, paragraphs with inline Markdown and TeX,
display equations with their original tags, cropped figures, rebuilt tables, lists and the reference list.
Tectonic compiles it; it ships inside the app (backend/tools, see scripts/fetch_tectonic.py) or comes from PATH.
A block whose TeX breaks the build is typeset again as plain text, so one bad formula never loses the PDF.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import langs
from .build import _TOKENS
from .i18n import tr
from .store import Workspace

MODES = ("both", "translation", "original")
# Page layouts: font size, line spread, page margins (geometry options), style of the second language, paragraph gap.
LAYOUTS = {
    "reading": ("12pt", "1.2", "margin=2.5cm", r"\color{black!60}", "0.7em"),  # default: on screen or a tablet
    "notes": ("12pt", "1.2", "top=2.5cm,bottom=2.5cm,left=2cm,right=6.5cm", r"\color{black!60}", "0.7em"),  # room for annotations
    "compact": ("11pt", "1.0", "margin=2.2cm", r"\small\color{black!62}", "0.45em"),  # fewest pages, for printing
}
_CJK_TARGETS = {"zh", "zh-hans", "zh-hant", "zh-cn", "zh-tw", "ja", "ko"}
_SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
            "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
# Symbols the Latin Modern text fonts lack: typeset them with the math font instead.
_MATHY = re.compile(r"[\u0370-\u03ff\u2190-\u21ff\u2200-\u22ff\u27c0-\u27ff\u2a00-\u2aff\u00b1\u00d7\u00f7\u2032\u2033]+")
_FOOTNOTE = re.compile(r"\[\^([^\]\s]{1,12})\]")
_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALIC = re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])")
_LABEL_BAD = re.compile(r"[^A-Za-z0-9:.\-]")
_TOP_ENV = re.compile(r"^\s*\\begin\{(equation|align|gather|multline|flalign|alignat|eqnarray)\*?\}")
_CJK_CHARS = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_ERROR_LINE = re.compile(r"error: paper\.tex:(\d+):")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd\ufffe\uffff]")  # left over from PDF text extraction


class ExportError(Exception):
    pass


def tectonic_path() -> str | None:
    """The engine bundled with the app (Resources/backend/tools) first, then PATH."""
    name = "tectonic.exe" if os.name == "nt" else "tectonic"
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        for base in (exe.parent, exe.parent.parent):  # Windows/Linux onefile, macOS onedir
            if (base / "tools" / name).is_file():
                return str(base / "tools" / name)
    return shutil.which("tectonic")


def _esc(text: str) -> str:
    text = _CONTROL.sub("", text)
    out = "".join(_SPECIAL.get(c, c) for c in text)
    return _MATHY.sub(lambda m: "$" + m.group(0) + "$", out)


def _label(key: str) -> str:
    return _LABEL_BAD.sub("-", key)


class _Doc:
    def __init__(self, ws: Workspace, paper: dict, mode: str, order: str, safe: set[str], layout: str = "reading",
                 refs: bool = True):
        self.ws, self.paper, self.mode, self.order, self.safe = ws, paper, mode, order, safe
        self.layout = layout if layout in LAYOUTS else "reading"
        self.refs = refs  # False: leave out the reference list
        self.lines: list[str] = []
        self.owner: list[str] = []  # block id of every output line, to map TeX errors back to blocks
        self.images: dict[str, Path] = {}
        self.labels = self._labels()
        self.block = ""

    def _labels(self) -> set[str]:
        keys = {"figure": ("fig", "num"), "table": ("tab", "num"), "math": ("eq", "tag"), "heading": ("sec", "num")}
        out = set()
        for b in self.paper.get("blocks", []):
            kind = keys.get(b.get("type"))
            if kind and b.get(kind[1]):
                out.add(kind[0] + ":" + str(b[kind[1]]))
        return out

    def anchor(self, key: str) -> str:
        return r"\phantomsection\label{" + _label(key) + "}" if key in self.labels else ""

    # ---------- inline text ----------
    def inline(self, text, flat: bool = False) -> str:
        """Markdown + TeX of one paragraph -> LaTeX. flat: for table cells, headings and link labels, where
        verbatim blocks and display math are not allowed."""
        text = _CONTROL.sub("", str(text or ""))
        safe = self.block in self.safe
        parts, pos = [], 0
        for m in _TOKENS.finditer(text):
            parts.append(self._plain(text[pos:m.start()]))
            parts.append(self._token(m, safe, flat))
            pos = m.end()
        parts.append(self._plain(text[pos:]))
        return "".join(parts)

    def _plain(self, text: str) -> str:
        notes: list[str] = []

        def note(m):
            notes.append(m.group(1))
            return f"\ue000{len(notes) - 1}\ue001"

        out = _esc(_FOOTNOTE.sub(note, text))
        out = _BOLD.sub(lambda m: r"\textbf{" + m.group(1) + "}", out)
        out = _ITALIC.sub(lambda m: r"\emph{" + m.group(1) + "}", out)
        return re.sub("\ue000(\\d+)\ue001", lambda m: r"\textsuperscript{" + _esc(notes[int(m.group(1))]) + "}", out)

    def _token(self, m: re.Match, safe: bool, flat: bool) -> str:
        ticks, code, dblock, dinline, bblock, pinline, label, url = m.groups()
        if ticks:
            if len(ticks) >= 3 and "\n" in code and flat:
                return r"\texttt{" + _esc(" ".join(re.sub(r"^[\w+-]*\r?\n", "", code).split())) + "}"
            if len(ticks) >= 3 and "\n" in code:
                body = re.sub(r"^[\w+-]*\r?\n", "", code).rstrip("\n").replace("\\end{verbatim}", "\\end {verbatim}")
                return "\n\\begin{verbatim}\n" + body + "\n\\end{verbatim}\n"
            return r"\texttt{" + _esc(code) + "}"
        if label is not None:
            words = self.inline(label.replace("\\[", "[").replace("\\]", "]"), flat=True)
            if url.startswith("#"):
                key = url[1:]
                return r"\hyperref[" + _label(key) + "]{" + words + "}" if key in self.labels else words
            if re.match(r"https?://", url):
                return r"\href{" + url.replace("\\", "/").replace("%", r"\%").replace("#", r"\#") + "}{" + words + "}"
            return words
        if safe:
            return r"\texttt{" + _esc(m.group(0)) + "}"
        if (dblock is not None or bblock is not None) and flat:
            return r"$\displaystyle " + " ".join((dblock if dblock is not None else bblock).split()) + "$"
        if dblock is not None or bblock is not None:
            return "\n\\[ " + (dblock if dblock is not None else bblock).strip() + " \\]\n"
        return "$" + (dinline if dinline is not None else pinline).strip().replace("\n", " ") + "$"

    # ---------- output ----------
    def emit(self, text: str):
        for line in text.split("\n"):
            self.lines.append(line)
            self.owner.append(self.block)

    def pair(self, en, zh) -> tuple[str, str]:
        """(main text, secondary text or '') for the chosen mode; a missing translation falls back to the original."""
        en, zh = str(en or "").strip(), str(zh or "").strip()
        if self.mode == "original":
            return en or zh, ""
        if self.mode == "translation" or not zh or not en or zh == en:
            return zh or en, ""
        return (en, zh) if self.order == "original" else (zh, en)

    def text_pair(self, en, zh, prefix: str = ""):
        main, alt = self.pair(en, zh)
        if main:
            self.emit(prefix + self.inline(main) + "\n")
        if alt:
            self.emit("\\begin{alttext}\n" + prefix + self.inline(alt) + "\n\\end{alttext}\n")

    # ---------- blocks ----------
    def heading(self, b: dict):
        main, alt = self.pair(b.get("en"), b.get("zh"))
        if not main:
            return
        cmd = {1: "section", 2: "subsection"}.get(int(b.get("level") or 1), "subsubsection")
        num = str(b.get("num") or "").strip()
        plain = re.sub(r"[$\\{}^_*`]|\]\([^)]*\)|\[", "", (num + " " + main).strip())[:120]
        self.emit("\\" + cmd + "*{" + (_esc(num) + r"\quad " if num else "") + self.inline(main, flat=True) + "}" + self.anchor("sec:" + num))
        self.emit(r"\addcontentsline{toc}{" + cmd + "}{" + _esc(plain).replace("$", "") + "}")
        if alt:
            self.emit(r"\nopagebreak\noindent{\altstyle " + self.inline(alt) + r"\par}\nopagebreak" + "\n")

    def para(self, b: dict):
        if b.get("role") == "footnote":
            mark = r"\textsuperscript{" + _esc(str(b["num"])) + "}" if b.get("num") else ""
            self.emit(r"\begin{footnotesize}")
            self.text_pair(b.get("en"), b.get("zh"), mark)
            self.emit(r"\end{footnotesize}" + "\n")
            return
        self.text_pair(b.get("en"), b.get("zh"))

    def math(self, b: dict):
        tex = _CONTROL.sub("", str(b.get("tex") or "")).strip()
        if not tex:
            return
        tag = str(b.get("tag") or "").strip()
        anchor = self.anchor("eq:" + tag) if tag else ""
        if b.get("id") in self.safe:
            self.emit(r"\begin{center}\texttt{" + _esc(tex) + "}" + (r"\hfill(" + _esc(tag) + ")" if tag else "") + r"\end{center}" + anchor)
            return
        if _TOP_ENV.match(tex):
            self.emit(anchor + "\n" + tex + "\n")
            return
        if "\\\\" in tex and "\\begin{" not in tex:
            env = "aligned" if "&" in tex else "gathered"
            tex = "\\begin{" + env + "}" + tex + "\\end{" + env + "}"
        tagged = (r" \tag{" + tag + "}") if tag and "\\tag" not in tex else ""
        self.emit(anchor + "\n\\[ " + tex + tagged + " \\]\n")

    def figure(self, b: dict):
        name = ""
        if b.get("src"):
            src = (self.ws.root / str(b["src"])).resolve()
            if src.is_file() and self.ws.root in src.parents:
                name = "figures/" + re.sub(r"[^A-Za-z0-9_-]", "-", str(b.get("id") or len(self.images))) + ".png"
                self.images[name] = src
        self.emit(r"\begin{center}" + self.anchor("fig:" + str(b.get("num") or "")))
        if name:
            self.emit(r"\includegraphics[max width=\linewidth,max height=0.55\textheight]{" + name + "}")
        self.emit(r"\end{center}")
        self.caption(b)

    def caption(self, b: dict):
        main, alt = self.pair(b.get("caption_en"), b.get("caption_zh"))
        if main:
            self.emit(r"\begin{captiontext}" + self.inline(main) + (r"\par{\altstyle " + self.inline(alt) + "}" if alt else "")
                      + r"\end{captiontext}" + "\n")

    def table(self, b: dict):
        head = [list(r) for r in (b.get("head") or []) if isinstance(r, list)]
        rows = [list(r) for r in (b.get("rows") or []) if isinstance(r, list)]
        self.emit(self.anchor("tab:" + str(b.get("num") or "")))
        self.caption(b)
        ncol = max((len(r) for r in head + rows), default=0)
        if not ncol:
            return
        align = (re.sub(r"[^lcr]", "", str(b.get("align") or "")) + "l" * ncol)[:ncol]
        longest = [max((len(str(r[i])) for r in head + rows if i < len(r)), default=0) for i in range(ncol)]
        wide = {i for i, n in enumerate(longest) if n > 40}
        spec = "".join(">{\\raggedright\\arraybackslash}X" if i in wide else align[i] for i in range(ncol))

        def row(cells: list) -> str:
            cells = [c if isinstance(c, str) else "" if c is None else str(c) for c in cells] + [""] * (ncol - len(cells))
            # "{}" keeps a cell starting with "[" from being read as the optional argument of \\ or \midrule
            return " & ".join(("{}" if c.lstrip().startswith("[") else "") + self.inline(c, flat=True) for c in cells) + r" \\"

        body = "\n".join([r"\toprule", *map(row, head), *([r"\midrule"] if head else []), *map(row, rows), r"\bottomrule"])
        if wide:
            self.emit("\\begin{center}\\small\\begin{tabularx}{\\linewidth}{" + spec + "}\n" + body + "\n\\end{tabularx}\\end{center}\n")
        else:
            self.emit("\\begin{center}\\small\\begin{adjustbox}{max width=\\linewidth}\\begin{tabular}{" + spec + "}\n"
                      + body + "\n\\end{tabular}\\end{adjustbox}\\end{center}\n")

    def list_(self, b: dict):
        items = [i for i in (b.get("items") or []) if isinstance(i, dict)]
        if not items:
            return
        env = "enumerate" if b.get("ordered") else "itemize"
        start = str(b.get("start") or "")
        self.emit("\\begin{" + env + "}" + ("[start=" + start + "]" if b.get("ordered") and start.isdigit() else ""))
        for it in items:
            main, alt = self.pair(it.get("en"), it.get("zh"))
            self.emit(r"\item " + ("{}" if main.lstrip().startswith("[") else "") + self.inline(main) + ((r"\par{\altstyle " + self.inline(alt) + "}") if alt else ""))
        self.emit("\\end{" + env + "}\n")

    def references(self, b: dict):
        main, _ = self.pair(b.get("en") or "References", b.get("zh"))
        self.emit(r"\section*{" + self.inline(main) + r"}\addcontentsline{toc}{section}{" + _esc(re.sub(r"[$\\{}]", "", main)) + "}")
        refs = [r for r in (self.paper.get("references") or []) if isinstance(r, dict) and r.get("text")]
        if refs:
            self.emit(r"\begin{small}\begin{description}[leftmargin=2.4em,style=sameline,font=\normalfont]")
            for r in refs:
                rid = str(r.get("id") or "")
                self.emit(r"\item[" + ("{[" + _esc(rid) + "]}" if rid else "") + "] " + self.inline(r["text"]))
            self.emit("\\end{description}\\end{small}\n")

    # ---------- document ----------
    def build(self) -> str:
        meta = self.paper.get("meta") or {}
        blocks = self.paper.get("blocks", [])
        cjk = str(meta.get("target") or "").lower() in _CJK_TARGETS or any(_CJK_CHARS.search(str(b.get("zh") or "")) for b in blocks[:60])
        self.block = "_title"
        self.emit(_preamble(cjk and self.mode != "original", self.layout))
        self.emit(r"\begin{document}")
        title, alt_title = self.pair(meta.get("title_en"), meta.get("title_zh"))
        self.emit(r"\begin{center}{\LARGE\bfseries " + self.inline(title) + r"\par}")
        if alt_title:
            self.emit(r"\medskip{\large\altstyle " + self.inline(alt_title) + r"\par}")
        if meta.get("authors"):
            self.emit(r"\medskip{" + _esc(str(meta["authors"])) + r"\par}")
        bits = [_esc(str(x)) for x in (meta.get("venue"), meta.get("year") or meta.get("date")) if x]
        if meta.get("doi"):
            doi = str(meta["doi"]).strip()
            bits.append(r"\href{https://doi.org/" + doi.replace("%", r"\%").replace("#", r"\#") + "}{doi:" + _esc(doi) + "}")
        if bits:
            self.emit(r"\smallskip{\small\color{black!60} " + ", ".join(bits) + r"\par}")
        self.emit("\\end{center}\\bigskip\n")
        handlers = {"heading": self.heading, "para": self.para, "math": self.math, "figure": self.figure,
                    "table": self.table, "list": self.list_, "references": self.references}
        for b in blocks:
            if b.get("type") == "references" and not self.refs:
                continue
            fn = handlers.get(b.get("type"))
            if fn:
                self.block = str(b.get("id") or "")
                fn(b)
        self.block = "_end"
        self.emit(r"\end{document}")
        return "\n".join(self.lines) + "\n"


def _preamble(cjk: bool, layout: str = "reading") -> str:
    size, spread, margins, alt, gap = LAYOUTS.get(layout, LAYOUTS["reading"])
    cjk_fonts = r"""\usepackage{xeCJK}
\IfFontExistsTF{PingFang SC}{\setCJKmainfont{PingFang SC}}{%
 \IfFontExistsTF{Microsoft YaHei}{\setCJKmainfont{Microsoft YaHei}}{%
  \IfFontExistsTF{Noto Sans CJK SC}{\setCJKmainfont{Noto Sans CJK SC}}{}}}
""" if cjk else ""
    return r"""% Exported by PaperLamp. Compile with XeLaTeX (Overleaf: Menu > Compiler > XeLaTeX) or Tectonic.
\documentclass[""" + size + r""",a4paper]{article}
\usepackage[""" + margins + r"""]{geometry}
\linespread{""" + spread + r"""}
\usepackage{amsmath,amssymb,mathtools}
\usepackage{fontspec}
\usepackage{unicode-math}
""" + cjk_fonts + r"""\usepackage{xcolor}
\usepackage{graphicx}
\usepackage[export]{adjustbox}
\usepackage{booktabs,tabularx,array}
\usepackage{enumitem}
\usepackage{xurl}
\usepackage[hidelinks]{hyperref}
\usepackage{bookmark}
\setlength{\parskip}{""" + gap + r"""}
\setlength{\parindent}{0pt}
\emergencystretch=2em
\newcommand{\altstyle}{""" + alt + r"""}
\newenvironment{alttext}{\par\vspace{-0.3em}\begingroup\altstyle\leftskip=0.9em}{\par\endgroup\vspace{0.3em}}
\newenvironment{captiontext}{\par\begingroup\small\leftskip=1.5em\rightskip=1.5em}{\par\endgroup\medskip}
\providecommand{\R}{\mathbb{R}}\providecommand{\N}{\mathbb{N}}\providecommand{\Z}{\mathbb{Z}}
\providecommand{\Q}{\mathbb{Q}}\providecommand{\Complex}{\mathbb{C}}
\providecommand{\argmin}{\operatorname*{arg\,min}}\providecommand{\argmax}{\operatorname*{arg\,max}}
\providecommand{\bold}[1]{\mathbf{#1}}\providecommand{\Bbb}[1]{\mathbb{#1}}
\providecommand{\lt}{<}\providecommand{\gt}{>}\providecommand{\bm}[1]{\boldsymbol{#1}}
"""


def latex_source(ws: Workspace, mode: str = "both", order: str = "translation",
                 safe: set[str] | None = None, layout: str = "reading",
                 refs: bool = True) -> tuple[str, dict[str, Path], list[str]]:
    """(document, {figure path inside the document: image file}, block id of every line)."""
    if mode not in MODES:
        raise ExportError(f"unknown mode {mode!r}")
    doc = _Doc(ws, ws.load("paper") or {}, mode, "original" if order == "original" else "translation", safe or set(), layout, refs)
    return doc.build(), doc.images, doc.owner


def _write(work: Path, tex: str, images: dict[str, Path]):
    from PIL import Image
    (work / "figures").mkdir(parents=True, exist_ok=True)
    (work / "paper.tex").write_text(tex, encoding="utf-8")
    for name, src in images.items():
        if (work / name).exists():
            continue
        try:
            with Image.open(src) as im:
                im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(work / name, "PNG")
        except OSError:
            pass


def _compile(exe: str, work: Path, timeout: int) -> tuple[Path | None, list[int], str]:
    proc = subprocess.run([exe, "-X", "compile", "--keep-logs", "-Z", "continue-on-errors", "paper.tex"],
                          cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log = (proc.stdout or "") + (proc.stderr or "")
    pdf = work / "paper.pdf"
    return (pdf if pdf.is_file() and pdf.stat().st_size else None), sorted({int(n) for n in _ERROR_LINE.findall(log)}), log


def file_stem(ws: Workspace, mode: str) -> str:
    meta = (ws.load("paper") or {}).get("meta") or {}
    stem = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "-", str(meta.get("title_en") or meta.get("title_zh") or ws.id))
    stem = re.sub(r"\s+", " ", stem).strip()[:80].rstrip(" .-") or ws.id
    suffix = {"both": "bilingual", "original": "original"}.get(mode) or langs.valid(meta.get("target"), "translation")
    return f"{stem} ({suffix})"


def export(ws: Workspace, mode: str = "both", order: str = "translation", fmt: str = "pdf",
           timeout: int = 240, layout: str = "reading", refs: bool = True) -> tuple[bytes, str]:
    """(file bytes, file name). fmt "pdf", or "tex" for a zip of paper.tex and its figures (for Overleaf)."""
    stem = file_stem(ws, mode)
    safe: set[str] = set()
    tex, images, owner = latex_source(ws, mode, order, safe, layout, refs)
    with tempfile.TemporaryDirectory(prefix="paperlamp-latex-") as tmp:
        work = Path(tmp)
        if fmt == "tex":
            _write(work, tex, images)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted(work.rglob("*")):
                    if f.is_file():
                        z.write(f, f.relative_to(work).as_posix())
            return buf.getvalue(), stem + ".zip"
        exe = tectonic_path()
        if not exe:
            raise ExportError(tr("找不到 LaTeX 排版程序 Tectonic。可以改为导出 LaTeX 源文件（.zip），用 Overleaf 编译。"))
        pdf, log = None, ""
        for _ in range(3):  # a block whose TeX fails is typeset again as plain text
            _write(work, tex, images)
            try:
                pdf, errors, log = _compile(exe, work, timeout)
            except subprocess.TimeoutExpired:
                raise ExportError(tr("LaTeX 排版超时。")) from None
            culprits = {owner[n - 1] for n in errors if 0 < n <= len(owner)} - {"", "_title", "_end"} - safe
            if not culprits:
                break
            safe |= culprits
            tex, images, owner = latex_source(ws, mode, order, safe, layout, refs)
        if pdf is None:
            detail = "\n".join(line for line in log.splitlines() if "error" in line.lower())[-600:] or log[-600:]
            raise ExportError(tr("LaTeX 排版失败：{msg}", msg=detail))
        return pdf.read_bytes(), stem + ".pdf"
