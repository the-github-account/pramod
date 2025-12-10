# ingestion.py
import tempfile
from pathlib import Path
import requests
import pdfplumber
import docx
import traceback

# optional OCR libs
OCR_AVAILABLE = True
try:
    from pdf2image import convert_from_path
    import pytesseract
except Exception:
    OCR_AVAILABLE = False

from utils import safe_write

def extract_text_from_pdf(path: str) -> str:
    text = ""
    try:
        with pdfplumber.open(path) as pdf:
            for p in pdf.pages:
                t = p.extract_text()
                if t:
                    text += t + "\n"
    except Exception:
        return ""
    return text

def extract_text_from_file(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(path)
    if ext == ".txt":
        try:
            return Path(path).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""
    if ext in (".docx", ".doc"):
        try:
            d = docx.Document(path)
            return "\n".join(p.text for p in d.paragraphs)
        except Exception:
            return ""
    return ""

def ocr_pdf(path: str) -> str:
    if not OCR_AVAILABLE:
        return ""
    text = ""
    try:
        pages = convert_from_path(path, dpi=200)
        for img in pages:
            text += pytesseract.image_to_string(img) + "\n"
    except Exception:
        traceback.print_exc()
        return ""
    return text

def download_pdf(url: str) -> str:
    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    safe_write(tmp.name, resp.content)
    return tmp.name
