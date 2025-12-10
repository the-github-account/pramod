# financial_parser.py
import re
from typing import List, Dict, Any

CURRENCY_RE = re.compile(r"(?P<currency>\$|USD|EUR|INR|₹|£|GBP|€)\s*(?P<amount>[0-9\.,]+)", re.I)
AMOUNT_RE = re.compile(r"(?<!\d)(?P<amount>\d{1,3}(?:[,\d]{0,3})?(?:\.\d+)?)(?!\d)")
INVOICE_RE = re.compile(r"(invoice\s*(no|#|number)?\s*[:#]?\s*(?P<inv>[A-Za-z0-9\-\/]+))", re.I)
TOTAL_RE = re.compile(r"\b(total|grand total|amount due|balance due)[:\s]*([A-Za-z₹$€£]*\s*)?(?P<amt>[0-9\.,]+)", re.I)
DATE_RE = re.compile(r"\b(\d{1,2}[\/\-\.\s]\d{1,2}[\/\-\.\s]\d{2,4}|\d{4}\-\d{1,2}\-\d{1,2})\b")

def _parse_number(s: str):
    if not s:
        return None
    s2 = s.replace(",", "").strip()
    try:
        return float(s2)
    except:
        return None

def find_amounts(text: str, top_n=10):
    found = []
    for m in CURRENCY_RE.finditer(text):
        amt = _parse_number(m.group("amount"))
        cur = m.group("currency")
        found.append({"amount": amt, "currency": cur, "context": text[m.start():m.start()+60]})
    if not found:
        for m in AMOUNT_RE.finditer(text):
            amt = _parse_number(m.group("amount"))
            found.append({"amount": amt, "currency": None, "context": text[m.start():m.start()+40]})
    return found[:top_n]

def find_invoice_numbers(text: str):
    invs = []
    for m in INVOICE_RE.finditer(text):
        invs.append(m.group("inv"))
    return invs

def find_totals(text: str):
    totals = []
    for m in TOTAL_RE.finditer(text):
        amt = _parse_number(m.group("amt"))
        totals.append({"amount": amt, "context": text[m.start():m.end()]})
    return totals

def find_dates(text: str):
    dates = []
    for m in DATE_RE.finditer(text):
        dates.append(m.group(0))
    return dates

def summarize_financial(parsed: Dict[str, Any]) -> str:
    lines = []
    if parsed.get("invoices"):
        lines.append(f"Found invoice numbers: {', '.join(parsed['invoices'])}")
    if parsed.get("totals"):
        tlines = []
        for t in parsed["totals"]:
            tlines.append(f"{t['amount']}")
        lines.append("Totals detected: " + ", ".join(tlines))
    if parsed.get("amounts"):
        top = parsed["amounts"][:5]
        lines.append("Top amounts: " + ", ".join(str(a['amount']) for a in top if a['amount'] is not None))
    if parsed.get("dates"):
        lines.append("Dates found: " + ", ".join(parsed['dates'][:5]))
    if not lines:
        return "No clear financial entities found."
    return "\\n".join(lines)

def parse_financial_document(text: str) -> Dict[str, Any]:
    amounts = find_amounts(text)
    invoices = find_invoice_numbers(text)
    totals = find_totals(text)
    dates = find_dates(text)
    summary = summarize_financial({"amounts": amounts, "invoices": invoices, "totals": totals, "dates": dates})
    return {"amounts": amounts, "invoices": invoices, "totals": totals, "dates": dates, "summary": summary}
