def ingest_text(text,name,doc_type=None,st_progress=None): 
    if st_progress: st_progress.progress(100)
def get_collection(name):
    class Dummy:
        def similarity_search(self,q,k=5):
            return []
    return Dummy()
def per_doc_collection(name): return f"doc_{name}"
