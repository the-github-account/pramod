# explanations.py
import json
import os
from typing import Optional, Dict, Any

from llm import generate_answer  # uses your existing llm.generate_answer()

ACRONYM_DB_PATH = "acronyms.json"
# structure: { "NLR": {"full_form": "...", "explanation": "...", "source": "llm" } }

def _ensure_db():
    if not os.path.exists(ACRONYM_DB_PATH):
        with open(ACRONYM_DB_PATH, "w", encoding="utf-8") as f:
            json.dump({}, f, indent=2, ensure_ascii=False)

def load_acronyms() -> Dict[str, Any]:
    _ensure_db()
    try:
        with open(ACRONYM_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_acronyms(d: Dict[str, Any]):
    with open(ACRONYM_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)

def normalize_key(k: str) -> str:
    return k.strip().upper()

def query_llm_for_acronym(acronym: str) -> Optional[Dict[str, str]]:
    """
    Ask the LLM for the full form and a one-line explanation.
    Returns {"full_form": "...", "explanation": "..."} or None on failure.
    """
    prompt = (
        f"You are a concise medical glossary assistant.\n"
        f"For the laboratory parameter or acronym: '{acronym}'\n"
        f"1) Provide the full form (short phrase) on the first line.\n"
        f"2) Provide a one-sentence clinical explanation/impact of this parameter on the second line.\n"
        f"Respond with exactly two lines; do not add extra commentary.\n"
    )
    try:
        resp = generate_answer(prompt)
        if not resp:
            return None
        # split into lines, keep first two non-empty lines
        lines = [l.strip() for l in resp.splitlines() if l.strip()]
        if not lines:
            return None
        full_form = lines[0]
        explanation = lines[1] if len(lines) > 1 else ""
        return {"full_form": full_form, "explanation": explanation}
    except Exception:
        return None

def get_acronym_info(acronym: str, use_llm: bool = True) -> Dict[str, str]:
    """
    Return dict with keys: full_form, explanation, source
    Always returns something; if nothing found, returns acronym as full_form and an empty explanation.
    """
    k = normalize_key(acronym)
    db = load_acronyms()
    if k in db:
        entry = db[k]
        entry.setdefault("source", "local")
        return entry
    # try some safe normalization: remove trailing punctuation/units
    short_k = k.strip().strip(":").strip()
    if short_k in db:
        entry = db[short_k]
        entry.setdefault("source", "local")
        return entry
    # not found: use LLM if allowed
    if use_llm:
        res = query_llm_for_acronym(acronym)
        if res:
            entry = {"full_form": res["full_form"], "explanation": res["explanation"], "source": "llm"}
            db[k] = entry
            save_acronyms(db)
            return entry
    # fallback: return acronym itself
    entry = {"full_form": acronym, "explanation": "", "source": "fallback"}
    db[k] = entry
    save_acronyms(db)
    return entry

