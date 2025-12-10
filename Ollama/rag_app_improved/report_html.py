# report_html.py
from datetime import datetime
from sparkline import sparkline_base64

def generate_html_report(patient_name, patient_id, report_date, tests, patterns, diffs, interpretation, history=None):
    rows = ""
    for t in tests:
        param = t.get("test", "")
        full_form = t.get("full_form", "")
        value = t.get("value", "")
        unit = t.get("unit", "")
        ref = f"{t.get('ref_low','')} – {t.get('ref_high','')}" if t.get("ref_low") else ""
        flag = t.get("flag", "")
        meaning = t.get("explanation", "")
        impact = t.get("impact", "")

        trend_html = ""
        if history and param.upper() in history:
            values = [v for (_, v) in history[param.upper()]]
            if values:
                try:
                    trend_html = f"<img src='{sparkline_base64(values)}' style='height:24px;'/>"
                except:
                    trend_html = ""

        row_class = ""
        if "HIGH" in str(flag).upper():
            row_class = "flag-high"
        if "LOW" in str(flag).upper():
            row_class = "flag-low"
        if "NORMAL" in str(flag).upper():
            row_class = "flag-normal"

        rows += f"""
        <tr class=\"{row_class}\">
            <td class='param'>{param}</td>
            <td class='small'>{full_form}</td>
            <td>{value}</td>
            <td>{unit}</td>
            <td class='small'>{ref}</td>
            <td>{flag}</td>
            <td class='small'>{meaning}</td>
            <td class='small'>{impact}</td>
            <td>{trend_html}</td>
        </tr>
        """

    pattern_html = "<ul>" + "".join(f"<li>{p}</li>" for p in patterns) + "</ul>"
    diff_html = "<ul>" + "".join(f"<li><b>{d['label']}</b> ({d['confidence']}) — {d['notes']}</li>" for d in diffs) + "</ul>"

    html = f"""<!doctype html>
<html>
<head>
<meta charset=\"utf-8\"/>
<title>{patient_name} — Clinical Report</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; }}
.card {{ padding: 16px; background:#fff; border-radius:8px; margin-bottom:18px; }}
table {{ width:100%; border-collapse: collapse; }}
th {{ background:#1f6feb; color:white; padding:8px; }}
td {{ padding:6px; border-bottom:1px solid #eee; }}
.flag-high td {{ background:#fff0f0; }}
.flag-low td {{ background:#fff8e6; }}
.flag-normal td {{ background:#f0fff4; }}
.param {{ font-weight:bold; }}
.small {{ font-size:12px; color:#666; }}
</style>
</head>
<body>

<h2>Clinical Laboratory Report</h2>

<div class=\"card\">
  <p><b>Patient:</b> {patient_name}<br/>
     <b>ID:</b> {patient_id}<br/>
     <b>Date:</b> {report_date}</p>
</div>

<div class=\"card\">
<h3>Clinical Parameter Summary</h3>
<table>
<thead>
<tr>
<th>Parameter</th>
<th>Full Form</th>
<th>Value</th>
<th>Unit</th>
<th>Ref Range</th>
<th>Flag</th>
<th>Meaning</th>
<th>Impact</th>
<th>Trend</th>
</tr>
</thead>
<tbody>
{rows}
</tbody>
</table>
</div>

<div class=\"card\">
<h3>Interpretation</h3>
<p>{interpretation}</p>
</div>

<div class=\"card\">
<h3>Detected Patterns</h3>
{pattern_html}
</div>

<div class=\"card\">
<h3>Differential Suggestions (Safe, Non-diagnostic)</h3>
{diff_html}
</div>

<div class=\"card\">
<h3>Safety Disclaimer</h3>
<p>This report is for informational purposes only and not a medical diagnosis.</p>
</div>

</body>
</html>"""
    return html
