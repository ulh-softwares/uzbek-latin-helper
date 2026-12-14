import shutil
import subprocess
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from .detector import LanguageDetector
from .translit import to_new_alphabet


def _convert_docx(src: Path, dst: Path, det: LanguageDetector) -> None:
    doc = Document(str(src))

    def process_paragraphs(paragraphs):
        for p in paragraphs:
            for run in p.runs:
                if run.text:
                    run.text = to_new_alphabet(run.text, det, skip_foreign=True)

    process_paragraphs(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                process_paragraphs(cell.paragraphs)
    for section in doc.sections:
        process_paragraphs(section.header.paragraphs)
        process_paragraphs(section.footer.paragraphs)
    doc.save(str(dst))


def _convert_xlsx(src: Path, dst: Path, det: LanguageDetector) -> None:
    wb = load_workbook(str(src))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and not cell.value.startswith("="):
                    cell.value = to_new_alphabet(cell.value, det, skip_foreign=True)
    wb.save(str(dst))


def _convert_pptx(src: Path, dst: Path, det: LanguageDetector) -> None:
    prs = Presentation(str(src))
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    for run in p.runs:
                        if run.text:
                            run.text = to_new_alphabet(run.text, det, skip_foreign=True)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        for p in cell.text_frame.paragraphs:
                            for run in p.runs:
                                if run.text:
                                    run.text = to_new_alphabet(run.text, det, skip_foreign=True)
    prs.save(str(dst))


def _convert_txt(src: Path, dst: Path, det: LanguageDetector) -> None:
    text = src.read_text("utf-8", errors="replace")
    dst.write_text(to_new_alphabet(text, det, skip_foreign=True), "utf-8")


def _export_to_pdf(src: Path, pdf_dst: Path) -> bool:
    ext = src.suffix.lower()
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            abs_src = str(src.resolve())
            abs_pdf = str(pdf_dst.resolve())
            if ext in (".doc", ".docx", ".txt"):
                app = win32com.client.DispatchEx("Word.Application")
                app.Visible = False
                doc = app.Documents.Open(abs_src)
                doc.SaveAs(abs_pdf, FileFormat=17)
                doc.Close(False)
                app.Quit()
                return pdf_dst.exists()
            elif ext in (".xls", ".xlsx"):
                app = win32com.client.DispatchEx("Excel.Application")
                app.Visible = False
                wb = app.Workbooks.Open(abs_src)
                wb.ExportAsFixedFormat(0, abs_pdf)
                wb.Close(False)
                app.Quit()
                return pdf_dst.exists()
            elif ext in (".ppt", ".pptx"):
                app = win32com.client.DispatchEx("PowerPoint.Application")
                pres = app.Presentations.Open(abs_src, WithWindow=False)
                pres.SaveAs(abs_pdf, 32)
                pres.Close()
                app.Quit()
                return pdf_dst.exists()
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        pass

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(pdf_dst.parent), str(src)],
                check=True,
                timeout=60,
            )
            generated = pdf_dst.parent / f"{src.stem}.pdf"
            if generated.exists():
                if generated != pdf_dst:
                    generated.replace(pdf_dst)
                return True
        except Exception:
            pass
    return False


def convert_office_file(src_path: str) -> tuple[Path, Path | None]:
    src = Path(src_path)
    ext = src.suffix.lower()
    det = LanguageDetector()
    out_orig = src.with_name(f"{src.stem}_uz_new{ext}")
    out_pdf = src.with_name(f"{src.stem}_uz_new.pdf")

    if ext == ".docx":
        _convert_docx(src, out_orig, det)
    elif ext == ".xlsx":
        _convert_xlsx(src, out_orig, det)
    elif ext == ".pptx":
        _convert_pptx(src, out_orig, det)
    elif ext == ".txt":
        _convert_txt(src, out_orig, det)
    else:
        raise ValueError(f"Unsupported format: {ext}")

    pdf_ok = _export_to_pdf(out_orig, out_pdf)
    return out_orig, (out_pdf if pdf_ok else None)
