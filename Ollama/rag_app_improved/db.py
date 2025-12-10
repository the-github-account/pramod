# db.py
import hashlib
import time
import os

# Note: we use langchain-text-splitters and langchain-chroma packages
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import OllamaEmbeddings
from langchain_chroma import Chroma

from config import CHROMA_DIR, MASTER_COLLECTION, CHUNK_SIZE, CHUNK_OVERLAP

os.makedirs(CHROMA_DIR, exist_ok=True)

def embedder():
    return OllamaEmbeddings(model=os.getenv("EMBED_MODEL", "mxbai-embed-large"))

def short_hash(text: str, length: int = 12):
    return hashlib.sha256(text.encode()).hexdigest()[:length]

def per_doc_collection(name: str) -> str:
    return f"{MASTER_COLLECTION}__{short_hash(name)}"

def get_collection(name: str):
    return Chroma(collection_name=name, persist_directory=CHROMA_DIR, embedding_function=embedder())

def chunk_text(text: str):
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    return splitter.split_text(text)

def ingest_text(text: str, doc_name: str, doc_type: str = "General", st_progress=None):
    chunks = chunk_text(text)
    # include doc_type in metadata for type-aware filtering
    metadatas = [{"source": doc_name, "type": doc_type} for _ in chunks]

    master = get_collection(MASTER_COLLECTION)
    total = len(chunks) if chunks else 1

    for i in range(0, total, 20):
        batch = chunks[i:i+20]
        batch_meta = metadatas[i:i+20]
        master.add_texts(batch, metadatas=batch_meta)
        if st_progress:
            pct = int(((i + len(batch)) / total) * 100)
            st_progress.progress(min(100, pct))
        time.sleep(0.01)

    # per-doc collection
    per_name = per_doc_collection(doc_name)
    try:
        Chroma.from_texts(chunks, embedding=embedder(), collection_name=per_name, persist_directory=CHROMA_DIR)
    except Exception:
        per_col = get_collection(per_name)
        per_col.add_texts(chunks, metadatas=metadatas)
