import json, os
STORE_PATH="document_store.json"
def load_document_store():
    if not os.path.exists(STORE_PATH): return {}
    return json.load(open(STORE_PATH))
def save_document_store(d):
    json.dump(d, open(STORE_PATH,"w"), indent=2)
