# explanations.py - persistent JSON-backed acronym store with LLM fallback
import json, os
from typing import Dict, Any, Optional
from llm import generate_answer

ACRONYM_DB_PATH = 'acronyms.json'

def _ensure_db():
    if not os.path.exists(ACRONYM_DB_PATH):
        with open(ACRONYM_DB_PATH,'w',encoding='utf-8') as f:
            json.dump({}, f, indent=2, ensure_ascii=False)

def load_acronyms() -> Dict[str, Any]:
    _ensure_db()
    try:
        with open(ACRONYM_DB_PATH,'r',encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def save_acronyms(d):
    with open(ACRONYM_DB_PATH,'w',encoding='utf-8') as f:
        json.dump(d, f, indent=2, ensure_ascii=False)

def normalize_key(k: str) -> str:
    return k.strip().upper()

def query_llm_for_acronym(acronym: str) -> Optional[Dict[str,str]]:
    prompt = (f"You are a concise medical glossary assistant.\n"
              f"For the laboratory parameter or acronym: '{acronym}'\n"
              "1) Provide the full form on the first line.\n"
              "2) Provide a one-sentence clinical explanation on the second line.\n"
              "Respond with exactly two lines.")
    resp = generate_answer(prompt)
    if not resp:
        return None
    lines = [l.strip() for l in resp.splitlines() if l.strip()]
    if not lines:
        return None
    full = lines[0]
    expl = lines[1] if len(lines) > 1 else ''
    return {'full_form': full, 'explanation': expl}

def get_acronym_info(acronym: str, use_llm: bool = True) -> Dict[str,str]:
    k = normalize_key(acronym)
    db = load_acronyms()
    if k in db:
        entry = db[k]
        entry.setdefault('source','local')
        return entry
    if use_llm:
        res = query_llm_for_acronym(acronym)
        if res:
            entry = {'full_form': res['full_form'], 'explanation': res['explanation'], 'source': 'llm'}
            db[k] = entry
            save_acronyms(db)
            return entry
    entry = {'full_form': acronym, 'explanation': '', 'source': 'fallback'}
    db[k] = entry
    save_acronyms(db)
    return entry
