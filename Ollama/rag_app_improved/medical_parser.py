# medical_parser.py
"""
Medical parser + hybrid enrichment:
- extracts tests, values, units, ranges, flags
- enriches each test using test_reference.json
- if missing, queries local LLM interface (generate_answer) as fallback
- saves LLM-generated entries to test_reference_custom.json
"""

import os
import re
import json
import threading
from datetime import datetime

# Optional local PDF extractor (if present)
try:
    from utils_pdf import extract_pdf
except Exception:
    extract_pdf = None

# LLM helper (use your project's llm.generate_answer)
try:
    from llm import generate_answer
except Exception:
    def generate_answer(prompt: str):
        # fallback stub for safety while offline; returns minimal JSON
        return '{"meaning": "", "impact": ""}'

# load the static reference file (curated)
REF_PATH = "test_reference.json"
CUSTOM_PATH = "test_reference_custom.json"
_LOCK = threading.Lock()


def _load_json_if_exists(path):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


# Primary reference and custom (LLM-generated) dicts
TEST_REF = _load_json_if_exists(REF_PATH)
TEST_CUSTOM = _load_json_if_exists(CUSTOM_PATH)


def _save_custom():
    """Persist TEST_CUSTOM to disk (thread-safe)."""
    with _LOCK:
        try:
            with open(CUSTOM_PATH, "w", encoding="utf-8") as f:
                json.dump(TEST_CUSTOM, f, indent=2, ensure_ascii=False)
        except Exception:
            pass


def _normalize_test_key(name: str) -> str:
    if not name:
        return ""
    k = re.sub(r"[^A-Za-z0-9 ]+", " ", name).strip().lower()
    k = re.sub(r"\s+", " ", k)
    return k


def _lookup_reference(test_name: str):
    """Return (meaning, impact, source) where source = 'ref'|'custom'|'llm'|'none'"""
    key = _normalize_test_key(test_name)
    if not key:
        return None, None, "none"

    # exact key in curated ref
    for d, src in ((TEST_REF, "ref"), (TEST_CUSTOM, "custom")):
        norm_map = { _normalize_test_key(k): k for k in d.keys() }
        if key in norm_map:
            orig_k = norm_map[key]
            val = d.get(orig_k, {})
            return val.get("meaning", ""), val.get("impact", ""), src

    # attempt simple substring match in TEST_REF (helps with unit variations)
    for orig_k in TEST_REF.keys():
        if key in _normalize_test_key(orig_k) or _normalize_test_key(orig_k) in key:
            v = TEST_REF.get(orig_k, {})
            return v.get("meaning", ""), v.get("impact", ""), "ref"

    # custom substring
    for orig_k in TEST_CUSTOM.keys():
        if key in _normalize_test_key(orig_k) or _normalize_test_key(orig_k) in key:
            v = TEST_CUSTOM.get(orig_k, {})
            return v.get("meaning", ""), v.get("impact", ""), "custom"

    return None, None, "none"


def _generate_reference_via_llm(test_name: str):
    """Ask the LLM (via your project's generate_answer) to produce a short JSON {'meaning':..., 'impact':...}.
    This is used only as fallback and saved to TEST_CUSTOM.
    """
    prompt = (
        "You are a concise medical assistant. For the laboratory test named:\n\n"
        f"  {test_name}\n\n"
        "Provide a JSON object with two keys: \"meaning\" and \"impact\".\n"
        "- meaning: 12-30 words describing what the test measures.\n"
        "- impact: 12-40 words describing clinical significance of abnormal values (high/low) and common causes.\n\n"
        "Return ONLY valid JSON. Example:\n"
        '{\"meaning\": \"...\", \"impact\": \"...\"}\n'
    )
    try:
        out = generate_answer(prompt)
        # try parse JSON directly
        try:
            parsed = json.loads(out.strip())
            meaning = parsed.get("meaning", "").strip()
            impact = parsed.get("impact", "").strip()
        except Exception:
            # fall back to crude extraction: find first {...}
            jstart = out.find("{")
            jend = out.rfind("}") + 1
            if jstart >= 0 and jend > jstart:
                try:
                    parsed = json.loads(out[jstart:jend])
                    meaning = parsed.get("meaning", "").strip()
                    impact = parsed.get("impact", "").strip()
                except Exception:
                    meaning = ""
                    impact = ""
            else:
                meaning = ""
                impact = ""
    except Exception:
        meaning = ""
        impact = ""

    # Save into custom if we got anything useful
    if meaning or impact:
        with _LOCK:
            # store under the exact test_name to preserve display
            TEST_CUSTOM.setdefault(test_name, {})
            TEST_CUSTOM[test_name]["meaning"] = meaning
            TEST_CUSTOM[test_name]["impact"] = impact
            _save_custom()
        return meaning, impact, "llm"
    return "", "", "none"


# -----------------------
# Parsing helpers (simplified; reuse / adapt as needed)
# -----------------------
NUM_RE = re.compile(r"([-+]?\d+(?:[.,]\d+)?)([HLhl]?)")
RANGE_RE = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:[-–]|to)\s*([0-9]+(?:[.,][0-9]+)?)")
UNIT_RE = re.compile(r"(mg/dl|mg/dL|g/dL|gm/dL|mmol/L|uIU/mL|ug/dL|ng/ml|pg/ml|%|U/L|fL|/HPF)", re.IGNORECASE)
SECTION_KEYWORDS = ["lipid", "liver", "kft", "kidney", "electrolyte", "thyroid", "diabetes", "vitamin", "cbc", "urine", "anemia"]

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

# Simple preprocessing - preserve header patient lines
def _preprocess(pages):
    out = []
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
            out.append(ln)
    return out

def _is_section_header(line):
    l = line.lower()
    for k in SECTION_KEYWORDS:
        if k in l:
            return True
    if line.isupper() and 3 < len(line) < 60:
        return True
    return False

# parse simple tests using prior multi-line logic (kept concise)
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
        lo, hi = _parse_range(ln)
        if lo is None and hi is None:
            # look ahead a couple lines to find range like "Border Line : 150 - 199"
            for j in range(idx+1, min(idx+4, len(lines))):
                rlo, rhi = _parse_range(lines[j])
                if rlo is not None or rhi is not None:
                    lo, hi = rlo, rhi
                    break
        flag = _flag_from(val, lo, hi, rawv)
        return {
            "original_name": test_name,
            "value": val,
            "raw_value": rawv,
            "unit": unit,
            "reference_low": lo,
            "reference_high": hi,
            "flag": flag,
            "raw_text": ln
        }, consumed

    # multi-line: name then numeric on next line
    if idx + 1 < len(lines):
        next_ln = lines[idx+1]
        if NUM_RE.search(next_ln):
            test_name = ln.strip()
            val_line = next_ln
            val, unit, rawv = _parse_value_unit(val_line)
            lo, hi = _parse_range(val_line)
            if lo is None and hi is None:
                for j in range(idx+2, min(idx+5, len(lines))):
                    rlo, rhi = _parse_range(lines[j])
                    if rlo is not None or rhi is not None:
                        lo, hi = rlo, rhi
                        break
            flag = _flag_from(val, lo, hi, rawv)
            return {
                "original_name": test_name,
                "value": val,
                "raw_value": rawv,
                "unit": unit,
                "reference_low": lo,
                "reference_high": hi,
                "flag": flag,
                "raw_text": f"{ln} | {val_line}"
            }, 2

    # categorical pattern
    cat = re.search(r"(.+?)\s+(Negative|Positive|Normal|Absent|Present|Nil|Clear|Trace)\b", ln, re.IGNORECASE)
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
        end = headers[idx+1][0] if idx+1 < len(headers) else len(raw)
        sec_lines = raw[pos+1:end]
        sec_name = header.title()
        sections[sec_name] = {"raw_lines": sec_lines, "tests": {}}

    unparsed = []
    for sec_name, secdata in sections.items():
        lines = secdata.get("raw_lines", []) or []
        i = 0
        tests = {}
        while i < len(lines):
            ln = lines[i]
            # ignore obvious method/comment lines
            if re.search(r"^\(Method|^Method|^Comments|^Comment|Border Line|High :|Very High|^Low :", ln, re.IGNORECASE):
                i += 1
                continue
            test_obj, consumed = _merge_test(lines, i)
            if test_obj:
                # enrich with meaning/impact
                test_key_display = test_obj["original_name"]
                meaning, impact, src = _lookup_reference(test_key_display)
                if (meaning is None or impact is None) and src == "none":
                    meaning, impact, src = _generate_reference_via_llm(test_key_display)
                test_obj["meaning"] = meaning or ""
                test_obj["impact"] = impact or ""
                test_obj["meaning_source"] = src
                name_norm = _normalize_test_key(test_key_display)
                tests.setdefault(name_norm, []).append(test_obj)
            else:
                unparsed.append((sec_name, ln))
            i += max(1, consumed)
        sections[sec_name]["tests"] = tests

    return {
        "source": source,
        "sections": sections,
        "raw_lines": raw,
        "unparsed_lines": unparsed
    }


def parse_medical_pdf(input_data):
    """If input_data is path, try to extract pages via utils_pdf or pdfplumber externally; else treat as raw text."""
    if isinstance(input_data, str) and os.path.exists(input_data):
        if extract_pdf:
            extracted = extract_pdf(input_data)
            return parse_from_extracted(extracted, source=os.path.basename(input_data))
        # fallback: read raw bytes -> text
        try:
            with open(input_data, "rb") as f:
                raw = f.read().decode("utf-8", errors="ignore")
            return parse_from_extracted({"pages_text": [raw]}, source=os.path.basename(input_data))
        except Exception:
            return parse_from_extracted({"pages_text": []}, source=os.path.basename(input_data))
    # raw text input
    return parse_from_extracted({"pages_text": [input_data]}, source="raw_text")


# Patient info extractions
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
    """Convert parsed structure → section-wise table rows for DataFrame consumption."""
    tables = {}
    for section, secdata in parsed.get("sections", {}).items():
        rows = []
        for test_key, entries in secdata.get("tests", {}).items():
            for e in entries:
                rows.append({
                    "Test": test_key,  # normalized key
                    "DisplayName": e.get("original_name"),
                    "Value": e.get("raw_value") or e.get("value"),
                    "Unit": e.get("unit"),
                    "Low": e.get("reference_low"),
                    "High": e.get("reference_high"),
                    "Flag": e.get("flag"),
                    "Meaning": e.get("meaning", ""),
                    "Impact": e.get("impact", ""),
                    "MeaningSource": e.get("meaning_source", "none")
                })
        tables[section] = rows
    return tables

