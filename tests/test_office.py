"""Round-trip test: DOCX/XLSX/PPTX keep every non-text part byte-identical and only text changes."""
import sys, pathlib, tempfile, zipfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from docx import Document
import openpyxl, pptx
from ulh import office

td = pathlib.Path(tempfile.mkdtemp())
d = Document(); p = d.add_paragraph()
p.add_run("Bu S").bold = True; p.add_run("hahar g'oyat go'zal, men bu yerda ishlayman va o'qiyman, sayt: https://shop.uz/choy. Bizning shahar juda chiroyli, hamma yaxshi yashaydi.")
d.add_paragraph("She should check the church shop and the children's chess today.")
d.save(td / "a.docx")
wb = openpyxl.Workbook(); wb.active.append(["Shahar", "O'zbekiston chiroyli shahar"]); wb.save(td / "a.xlsx")
pr = pptx.Presentation(); sl = pr.slides.add_slide(pr.slide_layouts[1]); sl.shapes.title.text = "O'zbek tili shirin"; sl.placeholders[1].text = "Chiroyli shahar"; pr.save(td / "a.pptx")

bad = 0
for name in ("a.docx", "a.xlsx", "a.pptx"):
    r = office.convert_file(td / name, td / "out", make_pdf=False)
    A, B = zipfile.ZipFile(td / name), zipfile.ZipFile(r.output)
    same_list = A.namelist() == B.namelist()
    changed = [n for n in A.namelist() if A.read(n) != B.read(n)]
    only_text = all(office._is_text_part(n) for n in changed)
    ok = same_list and only_text and r.stats.edits > 0
    bad += not ok
    print("OK  " if ok else "FAIL", name, "edits:", r.stats.edits, "changed parts:", changed)
xml = zipfile.ZipFile(td / "out" / "a_new.docx").read("word/document.xml").decode()
assert "church" in xml and "https://shop.uz/choy" in xml and "ahar" in xml and "Ş" in xml, "docx content"
sys.exit(1 if bad else 0)
