# trend_analyzer.py
"""
Analyze trends across multiple parsed reports.
Input:
  points_list: list of tuples [(date_str, parsed_report), ...] in chronological order (oldest -> newest)
Behavior:
  - Extracts numeric timeseries per test by name across reports
  - Computes simple linear slope (value per report index), percent change, and a coarse trend label
Returns:
  {
    "tests": {
      "<test_name>": {
         "timeseries": [ {"date": d, "value": v}, ... ],
         "n": n,
         "slope": slope,
         "pct_change": pct_change,
         "trend": "increasing"/"decreasing"/"stable",
      }
    }
  }
Notes:
- You must pass date_strs in chronological order for pct_change to make sense.
"""

from typing import List, Tuple, Dict, Any
import math

def _linear_slope(values: List[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    x_mean = sum(xs) / n
    y_mean = sum(values) / n
    num = sum((xs[i] - x_mean) * (values[i] - y_mean) for i in range(n))
    den = sum((xs[i] - x_mean) ** 2 for i in range(n))
    return (num / den) if den != 0 else 0.0

def analyze_trends(points_list: List[Tuple[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """
    points_list: [(date_str, parsed_report), ...] chronological (oldest -> newest)
    parsed_report is the output of parse_medical_pdf(...)
    """
    # build per-test timeseries
    series_map: Dict[str, List[Tuple[str, float]]] = {}

    for date_str, parsed in points_list:
        sections = parsed.get("sections", {})
        for sec_name, sec in sections.items():
            tests = sec.get("tests", {})
            for tname, t in tests.items():
                val = t.get("value")
                if val is None:
                    continue
                # use canonical test name (tname)
                series_map.setdefault(tname, []).append((date_str, float(val)))

    # compute trends
    results = {"tests": {}}
    for tname, points in series_map.items():
        # ensure order preserved (user must pass chronological)
        dates = [p[0] for p in points]
        values = [p[1] for p in points]
        n = len(values)
        slope = _linear_slope(values)
        pct_change = ((values[-1] - values[0]) / values[0] * 100.0) if values and values[0] != 0 else float("nan")

        # simple heuristics
        if n < 2:
            trend = "insufficient_data"
        else:
            if abs(pct_change) < 5 and abs(slope) < 0.01:
                trend = "stable"
            elif pct_change >= 5 or slope > 0.01:
                trend = "increasing"
            elif pct_change <= -5 or slope < -0.01:
                trend = "decreasing"
            else:
                trend = "stable"

        results["tests"][tname] = {
            "timeseries": [{"date": d, "value": v} for d, v in points],
            "n": n,
            "slope": slope,
            "pct_change": pct_change,
            "trend": trend
        }

    return results

# Example usage:
# parsed1 = parse_medical_pdf("report_2023-07-04.pdf")
# parsed2 = parse_medical_pdf("report_2024-11-02.pdf")
# parsed3 = parse_medical_pdf("report_2025-07-01.pdf")
# trends = analyze_trends([("2023-07-04", parsed1), ("2024-11-02", parsed2), ("2025-07-01", parsed3)])
# print(trends["tests"]["Hemoglobin"])

