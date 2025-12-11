# medical_parser.py
"""
Robust medical PDF parser (grouped-by-sections).
- Input: path to PDF OR raw text string
- Output: dict {
    "source": "<filename or 'raw_text'>",
    "sections": {
       "Thyroid Profile": {
           "TSH": {"value": 1.92, "unit": "uIU/mL", "reference_low": 0.35, "reference_high": 5.5, "flag": "NORMAL", "explanation": "..."}
           ...
       },
       ...
    },
    "raw_lines": [...],            # preprocessed lines used for parsing
    "unparsed_lines": [...],       # lines that couldn't be parsed (for debugging)
}
Notes:
- Designed to handle Aarogya Pathcare style multi-page reports (see uploaded pdf). :contentReference[oaicite:1]{index=1}
"""

import os
import re
import json
from pathlib import Path
from typing import Dict, Any, List, Tuple

# local utilities
try:
    from utils_pdf import extract_pdf
except Exception:
    extract_pdf = None

try:
    from explanations import get_explanation
except Exception:
    def get_explanation(n): return ""

# load normalization map if available
NORMALIZATION_MAP = {}
try:
    with open("normalization.json", "r", encoding="utf-8") as nf:
        NORMALIZATION_MAP = json.load(nf)
except Exception:
    NORMALIZATION_MAP = {}

# Known section headers (case-insensitive, partial match)
SECTION_KEYWORDS = [
    "thyroid", "lipid", "liver", "liver function", "extended liver", "lft",
    "kidney", "kft", "electrolyte", "electrolytes", "diabetes", "hba1c",
    "vitamin", "vitamin profile", "complete blood count", "cbc", "urine",
    "urine examination", "anemia", "iron", "iron studies", "urine", "complete urine",
    "kidney function", "glucose", "diabetes profile", "hb a1c", "hbA1c"
]

# Regular expressions
NUM_RE = re.compile(r"([-+]?\d{1,3}(?:[.,]\d+)?(?:[eE][-+]?\d+)?)")
RANGE_RE = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:[-–to]+|to)\s*([0-9]+(?:[.,][0-9]+)?)", re.IGNORECASE)
UNIT_RE = re.compile(r"(mg/dl|g/dl|mmol/L|mmol/l|uIU/mL|µg/dL|ug/dL|pg/ml|%|mL/min/1.73|mL/min|mL/min/1.73 m2|mL/min/1.73|U/L|U/l|fL|FL|10\^3 /uL|10\^6/uL|10\^3/ul|10\^3 / uL|Ratio|mg/dL|mg/dl)", re.IGNORECASE)
# fallback unit catch-all (words or symbols)
GENERIC_UNIT_RE = re.compile(r"[A-Za-z/%µμ]+(?:\s*/\s*[A-Za-z%µμ]+)?")

# helpers
def _normalize_key(name: str) -> str:
    if not name:
        return name
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return NORMALIZATION_MAP.get(key, name.strip())

def _to_number(s: str):
    if s is None:
        return None
    s = str(s).strip().replace(",", "")
    try:
        if "." in s:
            return float(s)
        return float(s)
    except Exception:
        return None

def _parse_value_unit(text: str) -> Tuple[Any, str]:
    """Return (value, unit) from a text chunk like '132 mg/dl' or '36'"""
    if not text:
        return None, ""
    m = NUM_RE.search(text)
    unit = ""
    if m:
        val = _to_number(m.group(1))
        # unit: search after the number
        after = text[m.end():].strip()
        u_m = UNIT_RE.search(after)
        if u_m:
            unit = u_m.group(0).strip()
        else:
            # fallback generic unit
            u2 = GENERIC_UNIT_RE.search(after)
            if u2:
                unit = u2.group(0).strip()
        return val, unit
    else:
        return None, ""

def _parse_range(text: str) -> Tuple[Any, Any]:
    if not text:
        return None, None
    m = RANGE_RE.search(text.replace("–", "-"))
    if m:
        a = _to_number(m.group(1))
        b = _to_number(m.group(2))
        return a, b
    # narrative ranges like "Upto 200" or "<= 200"
    upto = re.search(r"upto\s*([0-9]+(?:[.,][0-9]+)?)", text, re.IGNORECASE)
    if upto:
        return None, _to_number(upto.group(1))
    ge = re.search(r">=\s*([0-9]+(?:[.,][0-9]+)?)", text)
    if ge:
        return _to_number(ge.group(1)), None
    return None, None

def _flag_value(value, low, high):
    if value is None:
        return None
    try:
        if low is not None and value < low:
            return "LOW"
        if high is not None and value > high:
            return "HIGH"
        return "NORMAL"
    except Exception:
        return None

# Preprocessing helpers
def _preprocess_pages(pages: List[str]) -> List[str]:
    """
    - Normalize whitespace
    - Split into meaningful lines
    - Remove repeated header blocks (Patient Name etc.)
    """
    cleaned_lines = []
    for p in pages:
        # replace non-breaking spaces and normalize
        txt = p.replace("\xa0", " ")
        # remove common repeated header blocks using heuristics
        # split lines and trim
        for ln in txt.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            # skip header lines that are repeated often
            if ln.startswith("Patient Name") or ln.startswith("Age/Sex") or ln.startswith("BarCode") or ln.startswith("Test Name"):
                continue
            cleaned_lines.append(ln)
    return cleaned_lines

def _is_section_header(line: str) -> bool:
    l = line.lower()
    for keyword in SECTION_KEYWORDS:
        if keyword in l:
            return True
    # some lines are clearly headers (ALL CAPS and short)
    if line.isupper() and len(line) < 80:
        return True
    return False

# Main parsing logic
def parse_from_extracted(extracted: Dict[str, Any], source="") -> Dict[str, Any]:
    """
    Build a grouped-by-sections structure from extracted pages/tables.
    Strategy:
      1) Preprocess pages into lines
      2) Identify section boundaries by scanning for section headers
      3) Within each section:
         - parse table rows if available
         - otherwise parse multi-line patterns (name on line, value on next)
         - also try inline patterns "NAME  value  range unit"
    """
    pages_text = extracted.get("pages_text", []) or []
    tables = extracted.get("tables", []) or []

    # 1) Prepare raw lines
    raw_lines = _preprocess_pages(pages_text)

    # 2) Build a list of candidate section starts with their indices
    section_indices = []
    for i, ln in enumerate(raw_lines):
        if _is_section_header(ln):
            section_indices.append((i, ln.strip()))

    # ensure document-level fallback if no headers detected
    if not section_indices:
        # treat whole doc as one section
        section_indices = [(0, "Full Report")]

    # 3) Build sections dictionary with slices of raw_lines
    sections = {}
    for idx_pos, (start_idx, header_line) in enumerate(section_indices):
        # determine end_idx
        if idx_pos + 1 < len(section_indices):
            end_idx = section_indices[idx_pos + 1][0]
        else:
            end_idx = len(raw_lines)
        sect_lines = raw_lines[start_idx+1:end_idx]  # lines after header belong to section
        sect_name = header_line.title()
        # normalize header name to friendly label
        # shorten long headers
        if len(sect_name) > 40:
            # pick first few words
            sect_name = " ".join(sect_name.split()[:4])
        sections[sect_name] = {
            "raw_lines": sect_lines,
            "tests": {}
        }

    # 4) Also map tables into sections using page numbers if available
    # tables entries: {"page": page_number, "rows": [...]}
    # attempt to assign table rows to a section by page location: find which section covers lines from that page
    # build page->line index mapping (approx): naive approach -> split pages into chunks
    page_line_offsets = []
    cum = 0
    for p in pages_text:
        lines_in_page = len([ln for ln in p.splitlines() if ln.strip()])
        page_line_offsets.append((cum, cum + lines_in_page))
        cum += lines_in_page

    def _assign_table_to_section(tbl):
        # attempt to find a line in raw_lines that belongs to the same page start
        page = tbl.get("page", None)
        if page is None:
            return None
        # approximate: find section whose raw_lines include some lines from that page by index
        # we don't have exact mapping; simplest: check for section headers that appear on page text
        page_text = pages_text[page-1] if 0 <= page-1 < len(pages_text) else ""
        # find first header keyword in page_text
        for sec in list(sections.keys()):
            if sec.lower().split()[0] in page_text.lower():
                return sec
        # fallback: return first section
        return list(sections.keys())[0] if sections else None

    # 5) Parse table rows (high confidence)
    for tbl in tables:
        assigned = _assign_table_to_section(tbl)
        rows = tbl.get("rows", [])
        for row in rows:
            # tolerant padding
            row_cells = [ (c.strip() if c else "") for c in row ] + ["", "", "", ""]
            # heuristic: first non-empty cell is test name, next numeric cell is value
            name = row_cells[0] or row_cells[1] or row_cells[2]
            # build candidate text for value/unit/range from remaining cells
            candidate = " ".join(cell for cell in row_cells[1:5] if cell)
            value, unit = _parse_value_unit(candidate)
            low, high = _parse_range(candidate)
            norm = _normalize_key(name)
            test_obj = {
                "original_name": name,
                "name": norm,
                "value": value,
                "unit": unit,
                "reference_low": low,
                "reference_high": high,
                "flag": _flag_value(value, low, high),
                "explanation": get_explanation(norm),
                "confidence": 0.95
            }
            if assigned:
                sections.setdefault(assigned, {"raw_lines": [], "tests": {}})["tests"][norm] = test_obj
            else:
                # put into fallback section
                key = list(sections.keys())[0]
                sections[key]["tests"][norm] = test_obj

    # 6) Parse section raw_lines with multiline heuristics
    unparsed_lines = []
    for sec_name, sec_data in sections.items():
        lines = sec_data.get("raw_lines", [])
        i = 0
        while i < len(lines):
            ln = lines[i].strip()
            # skip fuzzy non-data lines
            if len(ln) < 2:
                i += 1
                continue

            # Case A: inline line e.g. "TSH 1.921 0.35 - 5.50 uIU/mL"
            inline_match = re.search(r"^([A-Za-z0-9\-\s\(\)/%µμ\.]{2,80})\s{2,}([0-9\.,]+(?:\s*[A-Za-z/%µμ]*)?)\s*(.*)$", ln)
            if inline_match:
                raw_name = inline_match.group(1).strip()
                value_unit_txt = inline_match.group(2).strip() + " " + (inline_match.group(3) or "")
                value, unit = _parse_value_unit(value_unit_txt)
                low, high = _parse_range(value_unit_txt)
                norm = _normalize_key(raw_name)
                sections[sec_name]["tests"][norm] = {
                    "original_name": raw_name,
                    "name": norm,
                    "value": value,
                    "unit": unit,
                    "reference_low": low,
                    "reference_high": high,
                    "flag": _flag_value(value, low, high),
                    "explanation": get_explanation(norm),
                    "confidence": 0.9
                }
                i += 1
                continue

            # Case B: multi-line pattern: name on this line, value on next line (common in this report)
            # e.g. "TOTAL CHOLESTEROL SERUM"  then later "132 Desirable : Upto 200 mg/dl"
            next_ln = lines[i+1].strip() if i+1 < len(lines) else ""
            # If next line contains a number, join
            if NUM_RE.search(next_ln):
                raw_name = ln
                combined = next_ln + " " + (lines[i+2].strip() if i+2 < len(lines) else "")
                value, unit = _parse_value_unit(combined)
                low, high = _parse_range(combined)
                norm = _normalize_key(raw_name)
                sections[sec_name]["tests"][norm] = {
                    "original_name": raw_name,
                    "name": norm,
                    "value": value,
                    "unit": unit,
                    "reference_low": low,
                    "reference_high": high,
                    "flag": _flag_value(value, low, high),
                    "explanation": get_explanation(norm),
                    "confidence": 0.85
                }
                # skip the next line(s) consumed
                i += 2
                continue

            # Case C: some lines have "NAME (Method : X)  value  range unit" -> value maybe on same or next line
            method_idx = None
            if "(Method" in ln or "Method :" in ln:
                # often the actual value is on the next line
                # find number in next lines
                j = i+1
                found = False
                while j < min(i+4, len(lines)):
                    if NUM_RE.search(lines[j]):
                        raw_name = ln
                        combined = " ".join(lines[j:j+2])
                        value, unit = _parse_value_unit(combined)
                        low, high = _parse_range(combined)
                        norm = _normalize_key(raw_name)
                        sections[sec_name]["tests"][norm] = {
                            "original_name": raw_name,
                            "name": norm,
                            "value": value,
                            "unit": unit,
                            "reference_low": low,
                            "reference_high": high,
                            "flag": _flag_value(value, low, high),
                            "explanation": get_explanation(norm),
                            "confidence": 0.8
                        }
                        found = True
                        break
                    j += 1
                if found:
                    i = j + 1
                    continue

            # If nothing matched, attempt looser inline numeric capture (e.g. "HDL 36 35.3 - 79.5 mg/dl")
            inline_loose = re.match(r"^([A-Za-z0-9\-\s\(\)/%µμ\.]{2,80})\s+([0-9\.,]+)\s*(.*)$", ln)
            if inline_loose:
                raw_name = inline_loose.group(1).strip()
                tail = inline_loose.group(2) + " " + (inline_loose.group(3) or "")
                value, unit = _parse_value_unit(tail)
                low, high = _parse_range(tail)
                norm = _normalize_key(raw_name)
                sections[sec_name]["tests"][norm] = {
                    "original_name": raw_name,
                    "name": norm,
                    "value": value,
                    "unit": unit,
                    "reference_low": low,
                    "reference_high": high,
                    "flag": _flag_value(value, low, high),
                    "explanation": get_explanation(norm),
                    "confidence": 0.8
                }
                i += 1
                continue

            # not parsed
            unparsed_lines.append((sec_name, ln))
            i += 1

    # 7) Tidy output: remove empty sections tests if none parsed
    sections_clean = {}
    for sname, sdata in sections.items():
        if sdata.get("tests"):
            sections_clean[sname] = sdata
        else:
            # still include empty sections but keep raw_lines for debugging
            sections_clean[sname] = sdata

    return {
        "source": source,
        "sections": sections_clean,
        "raw_lines": raw_lines,
        "unparsed_lines": unparsed_lines
    }

# Public entrypoint
def parse_medical_pdf(input_data) -> Dict[str, Any]:
    """
    Accepts:
      - a file path to a PDF (str) [preferred]
      - a raw text string (str)
    """
    # If path exists, do full pdf extraction
    if isinstance(input_data, str) and os.path.exists(input_data):
        if extract_pdf is None:
            raise RuntimeError("utils_pdf.extract_pdf not available; install / provide utils_pdf.py")
        extracted = extract_pdf(input_data)
        return parse_from_extracted(extracted, source=os.path.basename(input_data))
    # otherwise treat as raw text content
    extracted = {"pages_text": [input_data], "tables": []}
    return parse_from_extracted(extracted, source="raw_text")

# Backwards compatibility alias
def parse_medical_report(path_or_text):
    return parse_medical_pdf(path_or_text)


# Quick test helper when run standalone
if __name__ == "__main__":
    import sys, json
    if len(sys.argv) < 2:
        print("Usage: python medical_parser.py report.pdf")
        sys.exit(1)
    res = parse_medical_pdf(sys.argv[1])
    print(json.dumps(res, indent=2, ensure_ascii=False))

