#!/usr/bin/env python3

import os
import time
import json
import hashlib
import requests
import tempfile
import traceback
from pathlib import Path
from datetime import datetime

import streamlit as st
import pdfplumber
import docx

# Streamlit rerun API (NEW)
from streamlit.runtime.scriptrunner import RerunException, RerunData

# Chroma (updated import - no warnings)
from langchain_chroma import Chroma

# LangChain 0.2+ imports
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.llms import Ollama


# ============================================================
#                     CONFIG
# ============================================================
CHROMA_DIR = "chroma_db"
DOC_STORE_PATH = "document_store.json"
MASTER_COLLECTION = "rag_master"

EMBED_MODEL = "mxbai-embed-large"
LLM_MODEL = "llama3.1"

CHUNK_SIZE = 700
CHUNK_OVERLAP = 150
TOP_K = 4

os.makedirs(CHROMA_DIR, exist_ok=True)


# ============================================================
#         DOCUMENT STORE (Persistent Registry)
# ============================================================

def load_document_store():
    if os.path.exists(DOC_STORE_PATH):
        try:
            with open(DOC_STORE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_document_store(store):
    with open(DOC_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)

def short_hash(text: str, length=12):
    return hashlib.sha256(text.encode()).hexdigest()[:length]

def per_doc_collection(doc_name: str):
    return f"{MASTER_COLLECTION}__{short_hash(doc_name)}"


# ============================================================
#              TEXT EXTRACTION
# ============================================================

def extract_text_from_pdf(path: str):
    text = ""
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            t = p.extract_text()
            if t:
                text += t + "\n"
    return text

def extract_text_from_file(path: str):
    ext = Path(path).suffix.lower()

    if ext == ".pdf":
        return extract_text_from_pdf(path)

    if ext == ".txt":
        try:
            return Path(path).read_text(encoding="utf-8", errors="ignore")
        except:
            return ""

    if ext in (".docx", ".doc"):
        try:
            d = docx.Document(path)
            return "\n".join(p.text for p in d.paragraphs)
        except:
            return ""

    return ""

def download_pdf(url: str):
    r = requests.get(url, stream=True, timeout=30)
    r.raise_for_status()

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    with open(tmp.name, "wb") as f:
        for chunk in r.iter_content(1024 * 32):
            f.write(chunk)

    return tmp.name


# ============================================================
#             EMBEDDINGS + CHROMA
# ============================================================

def embedder():
    return OllamaEmbeddings(model=EMBED_MODEL)

def get_collection(name):
    return Chroma(
        collection_name=name,
        persist_directory=CHROMA_DIR,
        embedding_function=embedder()
    )

def chunk_text(text):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )
    return splitter.split_text(text)

def ingest_text(text, doc_name, st_progress=None):
    chunks = chunk_text(text)
    metas = [{"source": doc_name} for _ in chunks]

    master = get_collection(MASTER_COLLECTION)

    total = len(chunks) if chunks else 1

    for i in range(0, total, 20):
        batch = chunks[i:i+20]
        batch_meta = metas[i:i+20]
        master.add_texts(batch, metadatas=batch_meta)

        if st_progress:
            pct = int((i + len(batch)) / total * 100)
            st_progress.progress(min(100, pct))

        time.sleep(0.01)

    per_name = per_doc_collection(doc_name)

    try:
        Chroma.from_texts(
            chunks,
            embedding=embedder(),
            collection_name=per_name,
            persist_directory=CHROMA_DIR
        )
    except:
        per_col = get_collection(per_name)
        per_col.add_texts(chunks, metadatas=metas)

    if st_progress:
        st_progress.progress(100)


# ============================================================
#             LLM ANSWERING
# ============================================================

def safe_llm(prompt: str):
    llm = Ollama(model=LLM_MODEL)

    try:
        out = llm(prompt)
        if isinstance(out, str):
            return out
        if hasattr(out, "text"):
            return out.text
        return str(out)
    except:
        traceback.print_exc()

    try:
        out = llm.generate([prompt])
        return out.generations[0][0].text
    except:
        traceback.print_exc()
        return "LLM failed."


# ============================================================
#           STREAMLIT SESSION INIT
# ============================================================

doc_store = load_document_store()

if "document_store" not in st.session_state:
    st.session_state.document_store = doc_store

if "uploaded_docs" not in st.session_state:
    st.session_state.uploaded_docs = list(doc_store.keys())

if "text_store" not in st.session_state:
    st.session_state.text_store = {
        k: doc_store[k]["text"] for k in st.session_state.uploaded_docs
    }

if "chat" not in st.session_state:
    st.session_state.chat = []

if "ingest_running" not in st.session_state:
    st.session_state.ingest_running = False


# ============================================================
#                    STREAMLIT UI
# ============================================================

st.set_page_config(page_title="RAG Chat", layout="wide")
st.title("📚 RAG Chat — Ollama + Chroma")


# --------------------- SIDEBAR ---------------------
with st.sidebar:
    st.header("📄 Documents")

    if st.session_state.uploaded_docs:
        selected = st.radio("Select Document", st.session_state.uploaded_docs, index=None)
        if selected:
            st.subheader(selected)
            txt = st.session_state.text_store[selected]
            st.write((txt[:800] + "...") if len(txt) > 800 else txt)
    else:
        st.info("No documents yet.")


# --------------------- LAYOUT ---------------------
col1, col2 = st.columns([1, 2])


# ============================================================
#           INGESTION PANEL (LEFT)
# ============================================================
with col1:
    st.header("📥 Ingest Document")

    upload = st.file_uploader("Upload file (.pdf, .txt, .docx)", type=["pdf", "txt", "docx"])
    url = st.text_input("Or enter PDF URL")

    button_text = "⏳ Running..." if st.session_state.ingest_running else "Ingest"
    clicked = st.button(button_text, disabled=st.session_state.ingest_running)

    if clicked and not st.session_state.ingest_running:
        st.session_state.ingest_running = True
        raise RerunException(RerunData())

    if st.session_state.ingest_running:
        try:
            if upload:
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=Path(upload.name).suffix).name
                open(tmp, "wb").write(upload.read())
                name = upload.name
                text = extract_text_from_file(tmp)

            elif url.strip():
                tmp = download_pdf(url)
                name = url
                text = extract_text_from_file(tmp)

            else:
                st.error("Upload a file or enter a URL.")
                st.session_state.ingest_running = False
                raise RerunException(RerunData())

            # Save to persistent registry
            st.session_state.document_store[name] = {
                "text": text,
                "source": "upload" if upload else url,
                "ingested_at": datetime.utcnow().isoformat() + "Z"
            }
            save_document_store(st.session_state.document_store)

            # Update UI lists
            if name not in st.session_state.uploaded_docs:
                st.session_state.uploaded_docs.append(name)
                st.session_state.text_store[name] = text

            if not text.strip():
                st.warning("No text extracted. Possibly a scanned PDF.")
            else:
                p = st.progress(0)
                ingest_text(text, name, st_progress=p)
                st.success("Document ingested.")

        except Exception as e:
            st.error(f"Error: {e}")
            traceback.print_exc()

        # Reset and rerun UI
        st.session_state.ingest_running = False
        raise RerunException(RerunData())


# ============================================================
#                CHAT PANEL (RIGHT)
# ============================================================
with col2:
    st.header("💬 Ask Anything")

    scope_options = ["ALL"] + st.session_state.uploaded_docs
    scope = st.selectbox("Query Scope", scope_options)

    question = st.text_input("Your question")
    ask = st.button("Ask")

    if ask and question.strip():
        try:
            collection = MASTER_COLLECTION if scope == "ALL" else per_doc_collection(scope)
            db = get_collection(collection)

            docs = db.similarity_search(question, k=TOP_K)
            context = "\n\n".join(d.page_content for d in docs)

            prompt = f"""
Use ONLY this context to answer:

{context}

Question: {question}
"""

            answer = safe_llm(prompt)

            st.session_state.chat.append(("You", question))
            st.session_state.chat.append(("Assistant", answer))

        except Exception as e:
            st.error(str(e))
            traceback.print_exc()

    # Chat history
    for role, msg in reversed(st.session_state.chat):
        st.markdown(f"**{role}:** {msg}")

