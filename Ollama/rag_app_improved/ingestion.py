# ingestion.py
"""
Final ingestion pipeline compatible with new grouped-section medical parser.
- Extracts clean text for embeddings
- Stores structured data from parser inside document metadata (not embedded)
- Supports PDFs, TXT, DOCX
- NO deprecated OCR functions (OCR handled by medical_parser/utils_pdf)
"""

import tempfile
from pathlib import Path
import requests
import docx
import traceback

from utils import safe_write
from medical_parser import parse_medical_pdf


# ------------------------------------------------
# Download from URL → temp PDF
# ------------------------------------------------
def download_pdf(url: str) -> str:
    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    safe_write(tmp.name, resp.content)
    return tmp.name


# ------------------------------------------------
# MAIN EXTRACTOR
# Produces clean text for embeddings
# ------------------------------------------------
def extract_text_from_file(path: str, doc_type="Medical") -> str:
    ext = Path(path).suffix.lower()

    # ----------------------------------------------
    # MEDICAL PDF (with GROUPED sections)
    # ----------------------------------------------
    if doc_type.lower() == "medical" and ext == ".pdf":
        parsed = parse_medical_pdf(path)

        lines = []
        # Flatten grouped structure into embeddable text
        for sec_name, sec_data in parsed.get("sections", {}).items():
            tests = sec_data.get("tests", {})
            for test_name, t in tests.items():
                line = (
                    f"{sec_name} :: {test_name}: "
                    f"{t.get('value')} {t.get('unit','')} "
                    f"| ref={t.get('reference_low')}-{t.get('reference_high')} "
                    f"| flag={t.get('flag')}"
                )
                lines.append(line)

        return "\n".join(lines)

    # ----------------------------------------------
    # GENERIC PDF fallback (non-medical docs)
    # ----------------------------------------------
    if ext == ".pdf":
        try:
            import pdfplumber
            collected = ""
            with pdfplumber.open(path) as pdf:
                for p in pdf.pages:
                    t = p.extract_text() or ""
                    collected += t + "\n"
            return collected.strip()
        except Exception:
            traceback.print_exc()
            return ""

    # ----------------------------------------------
    # TEXT FILES
    # ----------------------------------------------
    if ext == ".txt":
        try:
            return Path(path).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""

    # ----------------------------------------------
    # WORD FILES
    # ----------------------------------------------
    if ext in (".doc", ".docx"):
        try:
            d = docx.Document(path)
            return "\n".join(p.text for p in d.paragraphs)
        except Exception:
            return ""

    # ----------------------------------------------
    # Unsupported extension
    # ----------------------------------------------
    return ""

