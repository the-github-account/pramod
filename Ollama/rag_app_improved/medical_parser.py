# medical_parser.py
"""
Smarter medical report parser:
- merges multi-line test descriptions into a single test row
- ignores method/comment noise lines
- extracts value, unit, reference ranges, flag
- preserves patient header lines
- provides extract_patient_info(parsed) and tableize(parsed)
"""

import os
import re
import json
from datetime import datetime

# optional PDF extractor (if present)
try:
    from utils_pdf import extract_pdf
except Exception:
    extract_pdf = None

# optional explanations
try:
    from explanations import get_explanation
except Exception:
    def get_explanation(name): return ""

# optional normalization map
try:
    with open("normalization.json", "r", encoding="utf-8") as f:
        NORMALIZATION = json.load(f)
except Exception:
    NORMALIZATION = {}

# regex patterns
NUM_RE = re.compile(r"([-+]?\d+(?:[.,]\d+)?)([HLhl]?)")
RANGE_RE = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:[-–]|to)\s*([0-9]+(?:[.,][0-9]+)?)")
UNIT_RE = re.compile(
    r"(mg/dl|mg/dL|g/dL|gm/dL|mmol/L|uIU/mL|ug/dL|ng/ml|pg/ml|%|U/L|fL|10\^6/uL|10\^3/uL|/HPF)",
    re.IGNORECASE,
)

SECTION_KEYWORDS = [
    "lipid", "liver", "lft", "kft", "kidney", "electrolyte",
    "diabetes", "thyroid", "vitamin", "cbc", "complete blood count",
    "urine", "anemia", "iron",
]

def _normalize_test_name(name: str) -> str:
    if not name:
        return name
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return NORMALIZATION.get(key, name.strip())

def _to_num(s):
    if s is None:
        return None
    try:
        return float(str(s).replace(",", ""))
    except:
        return None

def _parse_range(text):
    if not text:
        return None, None
    m = RANGE_RE.search(text)
    if m:
        return _to_num(m.group(1)), _to_num(m.group(2))
    m2 = re.search(r"upto\s*([0-9]+(?:[.,][0-9]+)?)", text, flags=re.IGNORECASE)
    if m2:
        return None, _to_num(m2.group(1))
    return None, None

def _parse_value_unit(text):
    if not text:
        return None, "", ""
    m = NUM_RE.search(text)
    if m:
        val = _to_num(m.group(1))
        suffix = m.group(2) or ""
        rawv = (m.group(1) + suffix).strip()
        unit_m = UNIT_RE.search(text[m.end():])
        unit = unit_m.group(0) if unit_m else ""
        return val, unit, rawv
    cat = re.search(r"\b(Negative|Positive|Normal|Absent|Present|Nil|Clear|Trace|Pale Yellow)\b", text, re.IGNORECASE)
    if cat:
        return cat.group(1), "", cat.group(1)
    return None, "", ""

def _flag_from(val, low, high, raw):
    if isinstance(raw, str) and raw.strip().upper().endswith(("H", "L")):
        return "HIGH" if raw.strip().upper().endswith("H") else "LOW"
    if isinstance(val, (int, float)):
        if low is not None and val < low:
            return "LOW"
        if high is not None and val > high:
            return "HIGH"
        return "NORMAL"
    return None

def _is_section_header(line):
    l = line.lower()
    for k in SECTION_KEYWORDS:
        if k in l:
            return True
    if line.isupper() and 3 < len(line) < 60:
        return True
    return False

def _preprocess(pages):
    lines = []
    for p in pages:
        if not p:
            continue
        p = p.replace("\xa0", " ")
        for ln in p.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            if ln.startswith("Page "):
                continue
            lines.append(ln)
    return lines

# noise detection: method/comment lines which we will not treat as test starts
_NOISE_PATTERNS = [
    r"^\(Method", r"^Method\s*[:\-]?", r"^Comments\s*[:\-]?", r"^Comment\s*[:\-]?",
    r"^High\s*[:\-]?", r"^Very High", r"Border\s*Line", r"^Low\s*[:\-]?"
]

def _is_noise_line(ln: str) -> bool:
    for p in _NOISE_PATTERNS:
        if re.search(p, ln, flags=re.IGNORECASE):
            return True
    return False

def _collect_reference_from_following(lines, start_idx, max_lookahead=3):
    for j in range(start_idx + 1, min(start_idx + 1 + max_lookahead, len(lines))):
        ln = lines[j]
        r_lo, r_hi = _parse_range(ln)
        if r_lo is not None or r_hi is not None:
            return r_lo, r_hi
        m = re.search(r"(upto|<=|≤)\s*([0-9]+(?:[.,][0-9]+)?)", ln, flags=re.IGNORECASE)
        if m:
            return None, _to_num(m.group(2))
    return None, None

def _merge_test(lines, idx):
    ln = lines[idx]
    consumed = 1

    # one-line pattern: name ... value
    m = re.match(r"^(.+?)\s+([-+]?\d[0-9.,]*[HLhl]?)\b(.*)$", ln)
    if m:
        test_name = m.group(1).strip()
        val_part = m.group(2)
        tail = (m.group(3) or "").strip()
        val, unit, rawv = _parse_value_unit(val_part + " " + tail)
        if not unit:
            unit_m = UNIT_RE.search(tail)
            unit = unit_m.group(0) if unit_m else ""
        lo, hi = _parse_range(ln)
        if lo is None and hi is None:
            lo, hi = _collect_reference_from_following(lines, idx)
        flag = _flag_from(val, lo, hi, rawv)
        return {
            "original_name": test_name,
            "value": val,
            "raw_value": rawv,
            "unit": unit,
            "reference_low": lo,
            "reference_high": hi,
            "flag": flag,
            "explanation": get_explanation(_normalize_test_name(test_name)),
            "raw_text": ln
        }, consumed

    # multi-line: name on this line, numeric on next
    if idx + 1 < len(lines):
        next_ln = lines[idx + 1]
        nm = NUM_RE.search(next_ln)
        if nm:
            test_name = ln.strip()
            val_line = next_ln
            val, unit, rawv = _parse_value_unit(val_line)
            lo, hi = _parse_range(val_line)
            if lo is None and hi is None:
                lo, hi = _collect_reference_from_following(lines, idx + 1)
            flag = _flag_from(val, lo, hi, rawv)
            return {
                "original_name": test_name,
                "value": val,
                "raw_value": rawv,
                "unit": unit,
                "reference_low": lo,
                "reference_high": hi,
                "flag": flag,
                "explanation": get_explanation(_normalize_test_name(test_name)),
                "raw_text": f"{ln} | {val_line}"
            }, 2

    # categorical pattern
    cat = re.search(r"(.+?)\s+(Negative|Positive|Normal|Absent|Present|Nil|Clear|Trace)\b", ln, flags=re.IGNORECASE)
    if cat:
        test_name = cat.group(1).strip()
        rawv = cat.group(2)
        return {
            "original_name": test_name,
            "value": rawv,
            "raw_value": rawv,
            "unit": "",
            "reference_low": None,
            "reference_high": None,
            "flag": None,
            "explanation": get_explanation(_normalize_test_name(test_name)),
            "raw_text": ln
        }, consumed

    return None, consumed

def parse_from_extracted(extracted, source=""):
    pages = extracted.get("pages_text", []) or []
    raw = _preprocess(pages)

    headers = [(i, raw[i]) for i in range(len(raw)) if _is_section_header(raw[i])]
    if not headers:
        headers = [(0, "Full Report")]

    sections = {}
    for idx, (pos, header) in enumerate(headers):
        end = headers[idx + 1][0] if idx + 1 < len(headers) else len(raw)
        sec_lines = raw[pos + 1:end]
        sec_name = header.title()
        sections[sec_name] = {"raw_lines": sec_lines, "tests": {}}

    unparsed_all = []
    for sec_name, secdata in sections.items():
        lines = secdata.get("raw_lines", []) or []
        i = 0
        tests = {}
        while i < len(lines):
            ln = lines[i]
            if _is_noise_line(ln):
                i += 1
                continue
            test_obj, consumed = _merge_test(lines, i)
            if test_obj:
                name_norm = _normalize_test_name(test_obj["original_name"])
                tests.setdefault(name_norm, []).append(test_obj)
            else:
                unparsed_all.append((sec_name, ln))
            i += max(1, consumed)
        sections[sec_name]["tests"] = tests

    return {
        "source": source,
        "sections": sections,
        "raw_lines": raw,
        "unparsed_lines": unparsed_all
    }

def parse_medical_pdf(input_data):
    if isinstance(input_data, str) and os.path.exists(input_data):
        extracted = extract_pdf(input_data) if extract_pdf else {"pages_text": [], "tables": []}
        return parse_from_extracted(extracted, source=os.path.basename(input_data))
    extracted = {"pages_text": [input_data], "tables": []}
    return parse_from_extracted(extracted, source="raw_text")

# PATIENT INFO EXTRACTION
_PATIENT_PATS = [
    r"Patient Name\s*[:\-]\s*(.+)",
    r"Patient\s*[:\-]\s*(.+)",
    r"PatientName\s*[:\-]\s*(.+)",
]

_DATE_PATS = [
    r"Sample Collection On\s*[:\-]\s*([0-9]{2}/[A-Za-z]{3}/[0-9]{4})",
    r"Reporting On\s*[:\-]\s*([0-9]{2}/[A-Za-z]{3}/[0-9]{4})",
    r"Collection On\s*[:\-]\s*([0-9]{2}/[A-Za-z]{3}/[0-9]{4})",
]

_LABID_PATS = [
    r"Lab Id\.?\s*[:\-]\s*(\S+)",
    r"Lab\s*ID\s*[:\-]\s*(\S+)"
]

_AGESEX_PATS = [
    r"Age\/Sex\s*[:\-]\s*([\d\sA-Za-z\/]+)",
    r"Age\s*[:\-]\s*([\d\sA-Za-z\/]+)"
]

def _find_first(patterns, lines):
    for ln in lines:
        for p in patterns:
            m = re.search(p, ln, flags=re.IGNORECASE)
            if m:
                return m.group(1).strip()
    return None

def _normalize_patient_name(name: str) -> str:
    if not name:
        return "unknown"
    name = re.sub(r"\b(Mr|Ms|Mrs|Dr|Master)\.?\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"[^A-Za-z\s]", " ", name)
    name = name.lower().strip()
    parts = name.split()
    return parts[0] if parts else "unknown"

def extract_patient_info(parsed):
    raw = parsed.get("raw_lines", []) if isinstance(parsed, dict) else []
    patient = _find_first(_PATIENT_PATS, raw)
    labid = _find_first(_LABID_PATS, raw)
    age_sex = _find_first(_AGESEX_PATS, raw)
    date_raw = _find_first(_DATE_PATS, raw)

    report_date = None
    if date_raw:
        try:
            dt = datetime.strptime(date_raw.split()[0], "%d/%b/%Y")
            report_date = dt.strftime("%Y-%m-%d")
        except Exception:
            report_date = date_raw

    return {
        "patient_name": _normalize_patient_name(patient),
        "patient_full": patient or "",
        "lab_id": labid,
        "age_sex": age_sex,
        "report_date": report_date
    }

def tableize(parsed):
    tables = {}
    for section, secdata in parsed.get("sections", {}).items():
        rows = []
        for test_name, entries in secdata.get("tests", {}).items():
            for e in entries:
                rows.append({
                    "Test": test_name,
                    "Value": e.get("raw_value") or e.get("value"),
                    "Unit": e.get("unit"),
                    "Low": e.get("reference_low"),
                    "High": e.get("reference_high"),
                    "Flag": e.get("flag"),
                    "Meaning": e.get("explanation")
                })
        tables[section] = rows
    return tables

