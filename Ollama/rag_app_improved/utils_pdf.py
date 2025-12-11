# utils_pdf.py
"""
Hybrid PDF extraction utilities.
Strategy:
  1) Try digital text extraction (pdfplumber).
  2) Extract tables using pdfplumber.
  3) If text is short or looks scanned, fallback to OCR using pdf2image + pytesseract.
Exports:
  - extract_pdf(path) -> {"pages_text": [...], "tables": [...], "metadata": {...}}
  - ocr_page_image(image) -> str
Note: Keep lightweight and return confidence hints for downstream parsing.
"""

from typing import List, Dict, Any
import io
import re
import os

# third-party libs
try:
    import pdfplumber
except Exception:
    pdfplumber = None

try:
    from pdf2image import convert_from_path
    import pytesseract
except Exception:
    convert_from_path = None
    pytesseract = None

# heuristics
SCANNED_TEXT_THRESHOLD = 100  # characters per page threshold for considering OCR fallback


def _clean_text(s: str) -> str:
    if not s:
        return ""
    # normalize whitespace and remove weird non-breaking spaces
    s = s.replace('\xa0', ' ')
    s = re.sub(r'\r\n', '\n', s)
    s = re.sub(r'[ \t]+', ' ', s)
    return s.strip()


def _looks_scanned(text: str) -> bool:
    if not text:
        return True
    # If very short, probably scanned or image-only.
    if len(text) < SCANNED_TEXT_THRESHOLD:
        return True
    # If it contains many weird characters, suspect OCR needs tuning
    weird = re.findall(r'[^\x00-\x7F]', text)
    return len(weird) > 50


def ocr_page_image(image) -> str:
    """
    Accepts a PIL image (as from pdf2image.convert_from_path).
    Returns OCRed text (pytesseract).
    """
    if pytesseract is None:
        raise RuntimeError("pytesseract is required for OCR fallback. Install pytesseract.")
    text = pytesseract.image_to_string(image)
    return _clean_text(text)


def extract_with_pdfplumber(path: str) -> Dict[str, Any]:
    """Extract text and tables using pdfplumber when available."""
    if pdfplumber is None:
        return {"pages_text": [], "tables": []}

    pages_text = []
    tables = []
    metadata = {}

    with pdfplumber.open(path) as pdf:
        metadata = pdf.metadata or {}
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages_text.append(_clean_text(text))
            # extract tables (list of rows)
            try:
                page_tables = page.extract_tables()
            except Exception:
                page_tables = []
            for tbl in page_tables:
                # normalize rows by joining nulls and trimming
                cleaned_rows = []
                for r in tbl:
                    # ensure string items
                    cleaned_rows.append([_clean_text(c) if c else "" for c in r])
                tables.append({"page": page.page_number, "rows": cleaned_rows})
    return {"pages_text": pages_text, "tables": tables, "metadata": metadata}


def ocr_fallback_extract(path: str) -> Dict[str, Any]:
    """Use pdf2image + pytesseract to OCR each page."""
    if convert_from_path is None or pytesseract is None:
        return {"pages_text": [], "tables": []}

    images = convert_from_path(path, dpi=200)
    pages_text = []
    for img in images:
        text = ocr_page_image(img)
        pages_text.append(text)
    # table extraction from OCR is brittle; we return pages_text for parser to attempt regex table extraction
    return {"pages_text": pages_text, "tables": []}


def extract_pdf(path: str) -> Dict[str, Any]:
    """
    Main entrypoint:
    returns:
      {
        "pages_text": [str...],
        "tables": [{"page": int, "rows": [[cell,...], ...]}, ...],
        "metadata": {...}
      }
    """
    # 1) try pdfplumber
    result = extract_with_pdfplumber(path)
    pages_text = result.get("pages_text", [])
    tables = result.get("tables", [])
    metadata = result.get("metadata", {})

    combined_text_len = sum(len(p) for p in pages_text)
    if _looks_scanned(" ".join(pages_text)):
        # fallback to OCR
        try:
            ocr_res = ocr_fallback_extract(path)
            # prefer OCR text if pdfplumber was poor
            if sum(len(p) for p in ocr_res.get("pages_text", [])) > combined_text_len:
                pages_text = ocr_res.get("pages_text", [])
                tables = ocr_res.get("tables", [])
        except Exception:
            # if OCR fails, keep original
            pass

    return {"pages_text": pages_text, "tables": tables, "metadata": metadata}

