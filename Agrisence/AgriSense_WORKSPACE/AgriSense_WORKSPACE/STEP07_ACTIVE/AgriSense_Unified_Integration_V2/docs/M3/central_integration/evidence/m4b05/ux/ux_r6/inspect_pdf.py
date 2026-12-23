"""UX-R6: reads the printed reports and writes facts about them. Text only; no picture is made.

    python inspect_pdf.py <folder with *.pdf> <result.json>      (needs pypdf)
"""
import json, pathlib, re, sys
from pypdf import PdfReader

out = {}
for file in sorted(pathlib.Path(sys.argv[1]).glob("*.pdf")):
    pdf = PdfReader(file)
    pages = [page.extract_text() for page in pdf.pages]
    text = "\n".join(pages)
    fonts = {}
    for number in range(1, len(pdf.xref_objStm) + sum(len(part) for part in pdf.xref.values()) + 1):
        font = pdf.get_object(number)
        if isinstance(font, dict) and font.get("/Type") == "/Font" and not str(font.get("/Subtype")).startswith("/CIDFont"):
            inner = font["/DescendantFonts"][0].get_object() if "/DescendantFonts" in font else font
            info = inner.get("/FontDescriptor")
            info = info.get_object() if info else {}
            fonts[str(font.get("/BaseFont"))] = any(key in info for key in ("/FontFile", "/FontFile2", "/FontFile3")) or font.get("/Subtype") == "/Type3"
    box = pdf.pages[0].mediabox
    out[file.stem] = {
        "pages": len(pages),
        "a4": abs(float(box.width) - 595) < 2 and abs(float(box.height) - 842) < 2,
        "title": pdf.metadata.title if pdf.metadata else None,
        "language": str(pdf.trailer["/Root"].get("/Lang")),
        "tagged": bool((pdf.trailer["/Root"].get("/MarkInfo") or {}).get("/Marked")),
        "fonts_embedded": fonts,
        "arabic_letters": len(re.findall(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]", text)),
        "characters": len(text),
        "watering_headings_on_pages": [n + 1 for n, page in enumerate(pages) if "Allowed by" in page or "المسموح" in page],
        "characters_per_page": [len(page) for page in pages],
        "raw_words": sorted(set(re.findall(r"\b[a-z0-9]+_[a-z0-9_]+\b|/api/\S*|\bplot-\d\b|\bfarm-a\b|undefined|\bNaN\b", text))),
        "practice_or_example_named": bool(re.search(r"practice|example|تدريب|تجريبي|مثال|اصطناعي", text)),
    }
pathlib.Path(sys.argv[2]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps(out, indent=1, ensure_ascii=False))
