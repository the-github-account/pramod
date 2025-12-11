# trend_detection.py
"""
Detect simple trends for a numeric lab parameter across multiple reports.
Exports:
  - detect_trend(timeseries:list[ (date_str, numeric_value) ]) -> {trend, slope, details}
Simple linear slope (least-squares) is computed if >=2 points.
"""

from typing import List, Tuple, Dict, Any
import math

def detect_trend(points: List[Tuple[str, float]]) -> Dict[str, Any]:
    """
    points: list of (date_str, numeric_value). date_str is not parsed into datetime here;
    order is assumed chronological (oldest -> newest).
    Returns:
      {
        "trend": "increasing" | "decreasing" | "stable" | "insufficient_data",
        "slope": float (value per report index),
        "pct_change": float,
        "n": int
      }
    """
    n = len(points)
    if n < 2:
        return {"trend": "insufficient_data", "slope": 0.0, "pct_change": 0.0, "n": n}

    # convert to indices because dates may be irregular; indices preserve order
    ys = [float(v) for (_, v) in points]
    xs = list(range(n))

    # compute simple linear regression slope
    x_mean = sum(xs)/n
    y_mean = sum(ys)/n
    num = sum((xs[i]-x_mean)*(ys[i]-y_mean) for i in range(n))
    den = sum((xs[i]-x_mean)**2 for i in range(n))
    slope = num/den if den != 0 else 0.0

    pct_change = ((ys[-1] - ys[0]) / ys[0]*100.0) if ys[0] != 0 else float('inf')

    # heuristics for trend
    if abs(pct_change) < 5 and abs(slope) < 0.01:
        trend = "stable"
    elif pct_change >= 5 or slope > 0.01:
        trend = "increasing"
    elif pct_change <= -5 or slope < -0.01:
        trend = "decreasing"
    else:
        trend = "stable"

    return {"trend": trend, "slope": slope, "pct_change": pct_change, "n": n}

