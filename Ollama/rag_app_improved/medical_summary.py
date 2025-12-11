# medical_summary.py
"""
Create doctor-style and patient-friendly summaries from a parsed medical report.
Input: parsed = output of medical_parser.parse_medical_pdf(...) (grouped-by-sections)
Output:
  - summary_dict: structured summary with abnormal findings grouped by severity
  - doctor_text: concise doctor-style paragraph summary
  - patient_text: friendly-language summary suitable for patients
"""

from typing import Dict, Any, List, Tuple

def _severity_rank(flag: str) -> int:
    """Sort order: HIGH/LOW (2), BORDERLINE (1), NORMAL/None (0)."""
    if not flag:
        return 0
    f = flag.upper()
    if f in ("HIGH", "LOW"):
        return 2
    if "BORDER" in f or "SLIGHT" in f:
        return 1
    return 0

def summarize_parsed_report(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build a structured summary:
    {
      "abnormal": { section: [ {name, value, unit, ref_low, ref_high, flag, explanation}, ... ] },
      "normal": { section: [...] },
      "counts": { "total_tests": N, "abnormal_count": M },
      "doctor_summary": "...",
      "patient_summary": "..."
    }
    """
    sections = parsed.get("sections", {})
    abnormal = {}
    normal = {}
    total = 0
    abnormal_count = 0
    notable_lines: List[str] = []

    for sec_name, sec in sections.items():
        tests = sec.get("tests", {})
        for tname, t in tests.items():
            total += 1
            flag = t.get("flag")
            entry = {
                "name": tname,
                "original_name": t.get("original_name"),
                "value": t.get("value"),
                "unit": t.get("unit"),
                "reference_low": t.get("reference_low"),
                "reference_high": t.get("reference_high"),
                "flag": flag,
                "explanation": t.get("explanation", "")
            }
            if flag and flag.upper() != "NORMAL":
                abnormal.setdefault(sec_name, []).append(entry)
                abnormal_count += 1
                notable_lines.append(f"{tname} {flag}: {t.get('value')} {t.get('unit')}")
            else:
                normal.setdefault(sec_name, []).append(entry)

    # create doctor-style summary
    doctor_parts = []
    if abnormal_count == 0:
        doctor_parts.append("All reported parameters are within normal limits.")
    else:
        doctor_parts.append(f"{abnormal_count} of {total} tests show abnormalities.")
        # Sort sections by severity (most severe first)
        def sec_severity(sec_items):
            return max((_severity_rank(it.get("flag")) for it in sec_items), default=0)
        sorted_sections = sorted(abnormal.items(), key=lambda kv: -sec_severity(kv[1]))
        for sec_name, items in sorted_sections:
            # list top 2 abnormalities per section
            items_sorted = sorted(items, key=lambda it: -_severity_rank(it.get("flag")))
            top = items_sorted[:3]
            parts = ", ".join(f"{it['name']} ({it['flag']}, {it['value']} {it.get('unit','')})" for it in top)
            doctor_parts.append(f"In {sec_name}: {parts}.")

    doctor_text = " ".join(doctor_parts)

    # patient-friendly summary
    if abnormal_count == 0:
        patient_text = "Your test results are generally normal. No significant abnormalities were detected."
    else:
        patient_text = "Some tests show values outside the usual range. Key findings: " + "; ".join(notable_lines) + ". Please consult your doctor for interpretation."

    summary = {
        "abnormal": abnormal,
        "normal": normal,
        "counts": {"total_tests": total, "abnormal_count": abnormal_count},
        "doctor_summary": doctor_text,
        "patient_summary": patient_text
    }
    return summary


# Convenience wrapper to produce both structured summary and texts
def generate_report_summary(parsed_report: Dict[str, Any]) -> Dict[str, Any]:
    parsed_summary = summarize_parsed_report(parsed_report)
    return parsed_summary


# Example usage:
# from medical_parser import parse_medical_pdf
# from medical_summary import generate_report_summary
# parsed = parse_medical_pdf("pdf.pdf")
# summary = generate_report_summary(parsed)
# print(summary["doctor_summary"])

