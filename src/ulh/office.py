"""Office-file conversion.

DOCX / XLSX / PPTX are ZIP packages of XML parts. We never regenerate a document: every part that
carries *visible text* is parsed, only the text nodes are rewritten, and every other byte of the
package (styles, images, charts, tables, drawings, relationships, fonts, ...) is copied unchanged.
That is why layout, pictures, tables and charts stay exactly where they were.

Text that is split over several formatted runs ("S" + "h" in two runs) is handled by converting the
whole paragraph at once and mapping every edit back onto the run it starts in.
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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Tuple

from lxml import etree

from .engine import DEFAULT_OPTIONS, Analysis, Options, analyze

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def q(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


OOXML_EXT = {".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".pptx", ".pptm", ".potx"}
LEGACY_EXT = {".doc", ".xls", ".ppt", ".rtf", ".odt", ".ods", ".odp"}
TEXT_EXT = {".txt", ".csv", ".md", ".srt", ".vtt"}
SUPPORTED_EXT = OOXML_EXT | LEGACY_EXT | TEXT_EXT

# which package parts carry text
_PART_RULES = [
    re.compile(r"^word/(document|header\d*|footer\d*|footnotes|endnotes|comments\w*)\.xml$"),
    re.compile(r"^word/(charts|diagrams|drawings)/[^/]+\.xml$"),
    re.compile(r"^xl/(sharedStrings|comments\d*)\.xml$"),
    re.compile(r"^xl/worksheets/[^/]+\.xml$"),
    re.compile(r"^xl/(drawings|charts|tables|diagrams|threadedComments)/[^/]+\.xml$"),
    re.compile(r"^ppt/(slides|slideLayouts|slideMasters|notesSlides|notesMasters|handoutMasters)/[^/]+\.xml$"),
    re.compile(r"^ppt/(charts|diagrams|comments)/[^/]+\.xml$"),
]


def _is_text_part(name: str) -> bool:
    return any(r.match(name) for r in _PART_RULES)


# --------------------------------------------------------------------------
# Paragraph extraction / write-back
# --------------------------------------------------------------------------
Segment = Tuple[Optional[etree._Element], str]


def _collect(root_el, ptag: str, ttag: str, break_tags: set, skip_tags: set) -> List[Segment]:
    segs: List[Segment] = []

    def walk(el):
        for ch in el:
            tag = ch.tag
            if tag == ptag or tag in skip_tags or not isinstance(tag, str):
                continue
            if tag == ttag:
                segs.append((ch, ch.text or ""))
            elif tag in break_tags:
                segs.append((None, "\n"))
            else:
                walk(ch)

    walk(root_el)
    return segs


def _paragraph_units(root) -> Iterator[List[Segment]]:
    """Yield the segment list of every text unit in an XML tree."""
    w_break = {q(W, "tab"), q(W, "br"), q(W, "cr"), q(W, "noBreakHyphen"), q(W, "ptab")}
    a_break = {q(A, "br")}
    for p in root.iter(q(W, "p")):
        yield _collect(p, q(W, "p"), q(W, "t"), w_break, set())
    for p in root.iter(q(A, "p")):
        yield _collect(p, q(A, "p"), q(A, "t"), a_break, set())
    # spreadsheet strings: <si> (shared) and <is> (inline); skip phonetic runs
    skip = {q(S, "rPh"), q(S, "phoneticPr")}
    for tag in (q(S, "si"), q(S, "is")):
        for si in root.iter(tag):
            segs: List[Segment] = []
            direct = si.find(q(S, "t"))
            if direct is not None:
                segs.append((direct, direct.text or ""))
            for r in si.findall(q(S, "r")):
                t = r.find(q(S, "t"))
                if t is not None:
                    segs.append((t, t.text or ""))
            yield segs
    # chart caches: <c:strCache><c:pt><c:v>
    for cache in list(root.iter(q(C, "strCache"))) + list(root.iter(q(C, "strLit"))):
        for v in cache.iter(q(C, "v")):
            yield [(v, v.text or "")]
    # PowerPoint legacy comments
    for t in root.iter(q(P, "text")):
        yield [(t, t.text or "")]


def _apply(segs: List[Segment], edits) -> int:
    text = "".join(t for _, t in segs)
    chars = list(text)
    ins = {}
    for e in edits:
        ins[e.start] = e.repl
        for i in range(e.start, e.end):
            chars[i] = ""
    pos, changed = 0, 0
    for el, t in segs:
        n = len(t)
        if el is not None:
            new = "".join(ins.get(i, "") + chars[i] for i in range(pos, pos + n))
            if new != t:
                el.text = new
                changed += 1
        pos += n
    return changed


# --------------------------------------------------------------------------
# Results / helpers
# --------------------------------------------------------------------------
@dataclass
class Stats:
    paragraphs: int = 0
    changed_paragraphs: int = 0
    edits: int = 0
    parts: int = 0


@dataclass
class ConvertResult:
    source: Path
    output: Optional[Path] = None
    pdf: Optional[Path] = None
    stats: Stats = field(default_factory=Stats)
    lang: str = "none"
    confident: bool = True
    warnings: List[str] = field(default_factory=list)


class NotUzbekError(Exception):
    """Raised when the file does not look like Uzbek text and force=False."""

    def __init__(self, lang: str):
        super().__init__(lang)
        self.lang = lang


ProgressCB = Callable[[int, str], None]


def _parse(data: bytes):
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False, huge_tree=True, strip_cdata=False)
    tree = etree.parse(io.BytesIO(data), parser)
    return tree


def _serialize(tree, original: bytes) -> bytes:
    standalone = b'standalone="yes"' in original[:200] or b"standalone='yes'" in original[:200]
    return etree.tostring(tree, xml_declaration=True, encoding="UTF-8", standalone=True if standalone else None)


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------
def _sample_text(path: Path, limit: int = 60_000) -> str:
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        return read_text_file(path)[0][:limit]
    buf, size = [], 0
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not _is_text_part(name) or size > limit or re.match(r"^ppt/(slideLayouts|slideMasters|notesMasters|handoutMasters)/", name):
                continue   # master/layout prompts ("Click to edit...") say nothing about the document language
            data = z.read(name)
            if name.startswith("xl/worksheets/") and b"inlineStr" not in data:
                continue
            tree = _parse(data)
            for segs in _paragraph_units(tree.getroot()):
                s = "".join(t for _, t in segs).strip()
                if s:
                    buf.append(s)
                    size += len(s)
    return "\n".join(buf)


def detect_language(path: Path) -> Analysis:
    path = Path(path)
    if path.suffix.lower() in LEGACY_EXT:
        with tempfile.TemporaryDirectory() as td:
            path = legacy_to_ooxml(path, Path(td))
            return analyze(_sample_text(path))
    return analyze(_sample_text(path))


# --------------------------------------------------------------------------
# OOXML conversion
# --------------------------------------------------------------------------
def convert_ooxml(src: Path, dst: Path, opts: Options = DEFAULT_OPTIONS, force: bool = False,
                  progress: Optional[ProgressCB] = None) -> Stats:
    stats = Stats()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        infos = zin.infolist()
        total = len(infos)
        for idx, info in enumerate(infos):
            data = zin.read(info.filename)
            name = info.filename
            if _is_text_part(name) and not (name.startswith("xl/worksheets/") and b"inlineStr" not in data):
                try:
                    tree = _parse(data)
                    root = tree.getroot()
                    part_changed = 0
                    for segs in _paragraph_units(root):
                        text = "".join(t for _, t in segs)
                        if not text.strip():
                            continue
                        stats.paragraphs += 1
                        a = analyze(text, force=force, opts=opts)
                        if a.edits:
                            part_changed += _apply(segs, a.edits)
                            stats.changed_paragraphs += 1
                            stats.edits += len(a.edits)
                    # Excel tables: column names must stay identical to the header cells
                    for col in root.iter(q(S, "tableColumn")):
                        nm = col.get("name")
                        if nm:
                            a = analyze(nm, force=force, opts=opts)
                            if a.edits:
                                col.set("name", a.converted)
                                part_changed += 1
                    if part_changed:
                        data = _serialize(tree, data)
                        stats.parts += 1
                except etree.XMLSyntaxError:
                    pass                        # leave an unreadable part untouched
            zout.writestr(info, data)           # keeps name, date, compression, attributes
            if progress:
                progress(int((idx + 1) * 100 / total), name)
    return stats


# --------------------------------------------------------------------------
# Plain text
# --------------------------------------------------------------------------
def read_text_file(path: Path) -> Tuple[str, str]:
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    for enc in ("cp1251", "cp1252"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8"


def convert_text_file(src: Path, dst: Path, opts: Options = DEFAULT_OPTIONS, force: bool = False) -> Stats:
    text, enc = read_text_file(src)
    stats = Stats()
    out = []
    for line in text.splitlines(keepends=True):
        stats.paragraphs += 1
        if line.strip():
            a = analyze(line, force=force, opts=opts)
            if a.edits:
                stats.changed_paragraphs += 1
                stats.edits += len(a.edits)
                line = a.converted
        out.append(line)
    result = "".join(out)
    # the new letters do not exist in cp125x -> always write Unicode
    write_enc = "utf-16" if enc == "utf-16" else ("utf-8-sig" if enc == "utf-8-sig" else "utf-8")
    Path(dst).write_bytes(result.encode(write_enc))
    return stats


# --------------------------------------------------------------------------
# External converters (LibreOffice / Microsoft Office)
# --------------------------------------------------------------------------
def find_soffice() -> Optional[str]:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        if base:
            cand = Path(base) / "LibreOffice" / "program" / "soffice.exe"
            if cand.exists():
                return str(cand)
    return None


def _run(cmd, timeout=240):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)


def _ps(script: str, timeout=240) -> bool:
    if sys.platform != "win32":
        return False
    try:
        r = _run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], timeout)
        return r.returncode == 0
    except Exception:
        return False


_OFFICE_TARGET = {".doc": (".docx", "word"), ".rtf": (".docx", "word"), ".odt": (".docx", "word"),
                  ".xls": (".xlsx", "excel"), ".ods": (".xlsx", "excel"),
                  ".ppt": (".pptx", "powerpoint"), ".odp": (".pptx", "powerpoint")}


def legacy_to_ooxml(src: Path, workdir: Path) -> Path:
    ext = src.suffix.lower()
    target, _app = _OFFICE_TARGET[ext]
    out = workdir / (src.stem + target)
    soffice = find_soffice()
    if soffice:
        r = _run([soffice, "--headless", "--convert-to", target.lstrip("."), "--outdir", str(workdir), str(src)])
        if out.exists():
            return out
    # Microsoft Office via COM
    s, o = str(src).replace("'", "''"), str(out).replace("'", "''")
    scripts = {
        "word": f"$a=New-Object -ComObject Word.Application;$a.Visible=$false;$d=$a.Documents.Open('{s}',$false,$true);$d.SaveAs2('{o}',16);$d.Close($false);$a.Quit()",
        "excel": f"$a=New-Object -ComObject Excel.Application;$a.Visible=$false;$a.DisplayAlerts=$false;$d=$a.Workbooks.Open('{s}');$d.SaveAs('{o}',51);$d.Close($false);$a.Quit()",
        "powerpoint": f"$a=New-Object -ComObject PowerPoint.Application;$d=$a.Presentations.Open('{s}',$true,$false,$false);$d.SaveAs('{o}',24);$d.Close();$a.Quit()",
    }
    if _ps(scripts[_OFFICE_TARGET[ext][1]]) and out.exists():
        return out
    raise RuntimeError("Для старых форматов (.doc/.xls/.ppt) нужен Microsoft Office или LibreOffice.")


def to_pdf(src: Path, dst: Path) -> bool:
    """Export an Office file to PDF. Microsoft Office (best fidelity) first, then LibreOffice."""
    src, dst = Path(src), Path(dst)
    ext = src.suffix.lower()
    s, o = str(src).replace("'", "''"), str(dst).replace("'", "''")
    if sys.platform == "win32":
        if ext in {".docx", ".docm", ".dotx"}:
            ok = _ps(f"$a=New-Object -ComObject Word.Application;$a.Visible=$false;$d=$a.Documents.Open('{s}',$false,$true);$d.ExportAsFixedFormat('{o}',17);$d.Close($false);$a.Quit()")
        elif ext in {".xlsx", ".xlsm"}:
            ok = _ps(f"$a=New-Object -ComObject Excel.Application;$a.Visible=$false;$a.DisplayAlerts=$false;$d=$a.Workbooks.Open('{s}');$d.ExportAsFixedFormat(0,'{o}');$d.Close($false);$a.Quit()")
        elif ext in {".pptx", ".pptm", ".potx"}:
            ok = _ps(f"$a=New-Object -ComObject PowerPoint.Application;$d=$a.Presentations.Open('{s}',$true,$false,$false);$d.SaveAs('{o}',32);$d.Close();$a.Quit()")
        else:
            ok = False
        if ok and dst.exists():
            return True
    soffice = find_soffice()
    if soffice:
        with tempfile.TemporaryDirectory() as td:
            _run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, str(src)], timeout=300)
            made = Path(td) / (src.stem + ".pdf")
            if made.exists():
                shutil.move(str(made), str(dst))
                return True
    return False


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def convert_file(src, out_dir: Optional[Path] = None, suffix: str = "_new", make_original: bool = True,
                 make_pdf: bool = True, opts: Options = DEFAULT_OPTIONS, force: bool = False,
                 progress: Optional[ProgressCB] = None) -> ConvertResult:
    src = Path(src)
    ext = src.suffix.lower()
    if ext not in SUPPORTED_EXT:
        raise ValueError(f"Формат {ext} не поддерживается")
    out_dir = Path(out_dir) if out_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    res = ConvertResult(source=src)

    with tempfile.TemporaryDirectory() as td:
        work = src
        if ext in LEGACY_EXT:
            if progress:
                progress(2, "legacy")
            work = legacy_to_ooxml(src, Path(td))
            ext = work.suffix.lower()
        det = analyze(read_text_file(work)[0][:60_000]) if ext in TEXT_EXT else analyze(_sample_text(work))
        res.lang, res.confident = det.lang, det.confident
        if not force and det.lang in ("en", "other", "ru"):
            raise NotUzbekError(det.lang)

        out_name = f"{src.stem}{suffix}{ext}"
        out_path = out_dir / out_name
        n = 1
        while out_path.exists():
            n += 1
            out_path = out_dir / f"{src.stem}{suffix}{n}{ext}"
        if ext in TEXT_EXT:
            res.stats = convert_text_file(work, out_path, opts, force)
        else:
            res.stats = convert_ooxml(work, out_path, opts, force, progress)

        if make_pdf and ext not in TEXT_EXT:
            pdf_path = out_path.with_suffix(".pdf")
            k = 1
            while pdf_path.exists():              # report.docx and report.xlsx must not overwrite each other
                k += 1
                pdf_path = out_path.with_name(f"{out_path.stem}_{k}.pdf")
            if to_pdf(out_path, pdf_path):
                res.pdf = pdf_path
            else:
                res.warnings.append("pdf_failed")
        if make_original or ext in TEXT_EXT:
            res.output = out_path
        else:
            if res.pdf is None and ext not in TEXT_EXT:
                res.output = out_path       # nothing else was produced - keep the file
            else:
                out_path.unlink(missing_ok=True)
    return res
