# ingestion.py
import tempfile
from pathlib import Path
import pdfplumber
import docx
import requests

from medical_parser import parse_medical_pdf
from utils import safe_write

def extract_text_from_pdf(path: str) -> str:
    """Extract selectable text using pdfplumber. Return empty string on failure."""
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

def rebuild_text_from_parsed(parsed, fallback_text: str) -> str:
    """Create a compact textual summary from structured parsed output used for embeddings."""
    if not parsed:
        return fallback_text or ""
    lines = []
    sections = parsed.get("sections", {}) or {}
    for sec_name, sec in sections.items():
        lines.append(f"=== {sec_name} ===")
        for test_name, entries in sec.get("tests", {}).items():
            for e in entries:
                val = e.get("raw_value") or e.get("value")
                unit = e.get("unit") or ""
                lo = e.get("reference_low")
                hi = e.get("reference_high")
                flag = e.get("flag") or ""
                meaning = e.get("meaning", "")
                impact = e.get("impact", "")
                ref = ""
                if lo is not None or hi is not None:
                    ref = f"({lo or ''}-{hi or ''})"
                # include brief meaning for context
                short_meaning = f" Meaning: {meaning}" if meaning else ""
                lines.append(f"{e.get('original_name')}: {val} {unit} {flag} {ref}.{short_meaning}".strip())
    out = "\n".join(lines)
    return out if len(out) > 10 else (fallback_text or "")

def extract_text_from_file(path: str, doc_type: str = None) -> str:
    """
    Extract text from file.
    For medical PDFs, parse structured data and rebuild a compact text summary (used for embedding).
    """
    ext = Path(path).suffix.lower()
    # PDF
    if ext == ".pdf":
        base_text = extract_text_from_pdf(path)
        if doc_type and doc_type.lower() == "medical":
            parsed = parse_medical_pdf(path)
            return rebuild_text_from_parsed(parsed, base_text)
        return base_text
    # TXT
    if ext == ".txt":
        try:
            t = Path(path).read_text(encoding="utf-8", errors="ignore")
            if doc_type and doc_type.lower() == "medical":
                parsed = parse_medical_pdf(t)
                return rebuild_text_from_parsed(parsed, t)
            return t
        except Exception:
            return ""
    # DOCX
    if ext in (".docx", ".doc"):
        try:
            d = docx.Document(path)
            t = "\n".join(p.text for p in d.paragraphs)
            if doc_type and doc_type.lower() == "medical":
                parsed = parse_medical_pdf(t)
                return rebuild_text_from_parsed(parsed, t)
            return t
        except Exception:
            return ""
    return ""

def download_pdf(url: str) -> str:
    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf").name
    with open(tmp, "wb") as f:
        f.write(resp.content)
    return tmp

