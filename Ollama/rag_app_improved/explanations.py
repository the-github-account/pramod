import json, os
from llm import generate_answer

ACRONYM_DB="acronyms.json"
def load(): return json.load(open(ACRONYM_DB)) if os.path.exists(ACRONYM_DB) else {}
def save(d): json.dump(d, open(ACRONYM_DB,"w"), indent=2)

def get_acronym_info(acr):
    acr=acr.upper()
    db=load()
    if acr in db: return db[acr]
    ans=generate_answer(f"Expand acronym {acr}")
    full=ans.splitlines()[0]
    db[acr]={"full_form":full,"explanation":"Auto explanation","source":"llm"}
    save(db)
    return db[acr]
