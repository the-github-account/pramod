# store.py
import json
import os
from config import DOC_STORE_PATH

def load_document_store():
    if os.path.exists(DOC_STORE_PATH):
        try:
            with open(DOC_STORE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_document_store(store):
    with open(DOC_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)
