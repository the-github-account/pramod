# medical_parser.py
import re
from typing import List, Dict, Any

COMMON_TESTS = [
    r"hemoglobin|hb",
    r"hematocrit|hct",
    r"white blood cell|wbc",
    r"red blood cell|rbc",
    r"platelet|platelets",
    r"glucose|blood sugar|random blood sugar|rbs|fbs|fasting blood sugar",
    r"creatinine",
    r"urea",
    r"bun",
    r"cholesterol",
    r"hdl",
    r"ldl",
    r"triglyceride|triglycerides",
    r"tsh",
    r"t3\\b",
    r"t4\\b",
    r"alt|sgpt",
    r"ast|sgot",
    r"bilirubin",
    r"potassium",
    r"sodium",
    r"calcium",
    r"vitamin d|vit d|vitamin-d",
]

NUMBER_RE = re.compile(r"(?P<number>[+-]?\d{1,3}(?:[,\d]{0,3})?(?:\.\d+)?)(?:\s*(?P<unit>mg/dL|g/dL|mmol/L|µmol/L|umol/L|IU/L|ng/mL|%|mmol/l|mg/l)?)", re.I)
REF_RE = re.compile(r"(?P<low>\d+(?:\.\d+)?)\s*[–\-to]{1,3}\s*(?P<high>\d+(?:\.\d+)?)")

def find_tests(text: str) -> List[Dict[str, Any]]:
    results = []
    tlower = text.lower()
    for pat in COMMON_TESTS:
        for m in re.finditer(pat, tlower):
            name_span = m.span()
            window_start = max(0, name_span[0] - 60)
            window_end = min(len(tlower), name_span[1] + 120)
            window = text[window_start:window_end]
            num_match = NUMBER_RE.search(window)
            ref_match = REF_RE.search(window)
            value = None
            unit = None
            ref_low = None
            ref_high = None
            flag = None
            if num_match:
                value = num_match.group("number").replace(",", "")
                unit = num_match.group("unit") or ""
                try:
                    v = float(value)
                except:
                    v = None
            else:
                v = None
            if ref_match:
                try:
                    ref_low = float(ref_match.group("low"))
                    ref_high = float(ref_match.group("high"))
                except:
                    ref_low = ref_high = None
            if v is not None and ref_low is not None and ref_high is not None:
                if v < ref_low:
                    flag = "LOW"
                elif v > ref_high:
                    flag = "HIGH"
                else:
                    flag = "NORMAL"
            raw_name = m.group(0)
            friendly = raw_name.upper()
            entry = {
                "test": friendly,
                "value": v,
                "value_raw": value,
                "unit": unit,
                "ref_low": ref_low,
                "ref_high": ref_high,
                "flag": flag,
                "context": window.strip()[:300],
            }
            results.append(entry)
    dedup = {}
    out = []
    for r in results:
        key = r["test"]
        if key not in dedup:
            dedup[key] = True
            out.append(r)
    return out

def summarize_tests(tests):
    if not tests:
        return "No common lab values detected."
    lines = []
    for t in tests:
        if t["value"] is None:
            lines.append(f"{t['test']}: value not found (context shown)." )
        else:
            s = f"{t['test']}: {t['value']} {t.get('unit','')}".strip()
            if t["flag"]:
                s += f" — {t['flag']}"
            if t["ref_low"] is not None:
                s += f" (ref: {t['ref_low']}–{t['ref_high']})"
            lines.append(s)
    return "\\n".join(lines)

def parse_medical_report(text: str):
    tests = find_tests(text)
    summary = summarize_tests(tests)
    disclaimer = ("Disclaimer: This is an automated extraction and NOT medical advice. " "For clinical interpretation consult a licensed healthcare professional.")
    return {"tests": tests, "summary": summary, "disclaimer": disclaimer}
