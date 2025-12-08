#!/usr/bin/env python3
"""
app.py
Final upgraded Streamlit RAG app with:
- Automatic OCR when needed (pytesseract + pdf2image)
- Word-by-word streaming output
- Multi-file drag & drop upload (auto-ingest)
- PDF viewer embedded in sidebar
- Delete document button (removes registry entry and rebuilds Chroma)
- Master + per-document collections
- Persistent document_store.json
"""

import os
import time
import json
import glob
import hashlib
import requests
import tempfile
import traceback
from pathlib import Path
from datetime import datetime

import streamlit as st
import pdfplumber
import docx

# Streamlit rerun API
from streamlit.runtime.scriptrunner import RerunException, RerunData

# Optional OCR libs (may not be installed)
try:
    from pdf2image import convert_from_path
    import pytesseract
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False

# Chroma (updated import)
from langchain_chroma import Chroma

# LangChain imports
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.llms import Ollama

# Utility
from tqdm import tqdm  # used only for CLI (if present)

# --------------------------
# Config
# --------------------------
CHROMA_DIR = "chroma_db"
DOC_STORE_PATH = "document_store.json"
MASTER_COLLECTION = "rag_master"

EMBED_MODEL = "mxbai-embed-large"
LLM_MODEL = "llama3.1"

CHUNK_SIZE = 700
CHUNK_OVERLAP = 150
TOP_K = 4

# streaming delay (seconds per word)
STREAM_WORD_DELAY = 0.03

os.makedirs(CHROMA_DIR, exist_ok=True)

# --------------------------
# Persistence helpers
# --------------------------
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

def short_hash(text: str, length=12):
    return hashlib.sha256(text.encode()).hexdigest()[:length]

def per_doc_collection(name: str):
    return f"{MASTER_COLLECTION}__{short_hash(name)}"

# --------------------------
# Text extraction
# --------------------------
def extract_text_from_pdf(path: str) -> str:
    text = ""
    try:
        with pdfplumber.open(path) as pdf:
            for p in pdf.pages:
                t = p.extract_text()
                if t:
                    text += t + "\n"
    except Exception:
        # fall back to empty
        return ""
    return text

def extract_text_from_doc(path: str) -> str:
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

def ocr_pdf(path: str) -> str:
    """Perform OCR on each page of PDF using pdf2image + pytesseract."""
    if not OCR_AVAILABLE:
        return ""
    text = ""
    try:
        # convert pages to images
        pages = convert_from_path(path, dpi=200)
        for img in pages:
            page_text = pytesseract.image_to_string(img)
            if page_text:
                text += page_text + "\n"
    except Exception as e:
        print("OCR failed:", e)
        return ""
    return text

def download_pdf(url: str) -> str:
    r = requests.get(url, stream=True, timeout=30)
    r.raise_for_status()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    with open(tmp.name, "wb") as f:
        for chunk in r.iter_content(1024 * 32):
            f.write(chunk)
    return tmp.name

# --------------------------
# Embeddings / Chroma helpers
# --------------------------
def embedder():
    return OllamaEmbeddings(model=EMBED_MODEL)

def get_collection(name: str):
    return Chroma(collection_name=name, persist_directory=CHROMA_DIR, embedding_function=embedder())

def chunk_text(text: str):
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    return splitter.split_text(text)

def ingest_text(text: str, doc_name: str, st_progress=None):
    chunks = chunk_text(text)
    metas = [{"source": doc_name} for _ in chunks]
    # master
    master = get_collection(MASTER_COLLECTION)
    total = len(chunks) if chunks else 1
    for i in range(0, total, 20):
        batch = chunks[i:i+20]
        batch_meta = metas[i:i+20]
        master.add_texts(batch, metadatas=batch_meta)
        if st_progress:
            pct = int(((i + len(batch)) / total) * 100)
            st_progress.progress(min(100, pct))
        time.sleep(0.01)
    # per doc
    per_name = per_doc_collection(doc_name)
    try:
        Chroma.from_texts(chunks, embedding=embedder(), collection_name=per_name, persist_directory=CHROMA_DIR)
    except Exception:
        per_col = get_collection(per_name)
        per_col.add_texts(chunks, metadatas=metas)
    if st_progress:
        st_progress.progress(100)

# When deleting documents we will rebuild DB from remaining docs:
def rebuild_chroma_from_store(doc_store):
    """Clear chroma_db and re-ingest all texts from doc_store."""
    import shutil
    if os.path.exists(CHROMA_DIR):
        shutil.rmtree(CHROMA_DIR)
    os.makedirs(CHROMA_DIR, exist_ok=True)
    # re-ingest all docs
    for name, meta in doc_store.items():
        text = meta.get("text", "")
        if text:
            # no per-doc progress here
            ingest_text(text, name, st_progress=None)

# --------------------------
# LLM and streaming
# --------------------------
def generate_answer(prompt: str) -> str:
    """Call the LLM synchronously and return full text."""
    llm = Ollama(model=LLM_MODEL)
    try:
        out = llm(prompt)
        if isinstance(out, str):
            return out
        if hasattr(out, "text"):
            return out.text
        return str(out)
    except Exception:
        traceback.print_exc()
    try:
        out = llm.generate([prompt])
        if hasattr(out, "generations"):
            return out.generations[0][0].text
        return str(out)
    except Exception:
        traceback.print_exc()
        return "LLM error."

def stream_answer_words(full_text: str, placeholder):
    """Simulate streaming by writing words one-by-one into placeholder."""
    words = full_text.split()
    built = []
    for w in words:
        built.append(w)
        placeholder.markdown(" ".join(built) + "▌")
        time.sleep(STREAM_WORD_DELAY)
    # final: remove cursor
    placeholder.markdown(" ".join(built))
    return " ".join(built)

# --------------------------
# Initialize session state
# --------------------------
doc_store = load_document_store()

if "document_store" not in st.session_state:
    st.session_state.document_store = doc_store

if "uploaded_docs" not in st.session_state:
    st.session_state.uploaded_docs = list(st.session_state.document_store.keys())

if "text_store" not in st.session_state:
    st.session_state.text_store = {k: st.session_state.document_store[k]["text"] for k in st.session_state.uploaded_docs}

if "chat" not in st.session_state:
    st.session_state.chat = []

if "ingest_running" not in st.session_state:
    st.session_state.ingest_running = False

# --------------------------
# Streamlit UI
# --------------------------
st.set_page_config(page_title="RAG Chat — OCR + Streaming", layout="wide")
st.title("📚 RAG Chat — Ollama + Chroma (OCR auto, streaming, multi-upload)")

# Sidebar: PDF viewer + document list + delete
with st.sidebar:
    st.header("📄 Documents")

    if st.session_state.uploaded_docs:
        selected = st.selectbox("Select document", st.session_state.uploaded_docs, index=0)
        st.session_state.selected_doc = selected
        st.markdown("---")
        st.subheader("Preview / PDF Viewer")
        txt = st.session_state.text_store.get(selected, "")
        # text preview
        st.write((txt[:800] + "...") if len(txt) > 800 else txt)

        st.markdown("---")
        # Try to show embedded PDF if source was a local upload or URL we downloaded
        src = st.session_state.document_store.get(selected, {}).get("source", "")
        if src and str(src).startswith("http"):
            # We previously stored source as URL; we may have downloaded when ingesting (not always).
            st.info("Original source is URL; PDF preview may not be available.")
        # If we have a local temp path in metadata, attempt to show it:
        local_path = st.session_state.document_store.get(selected, {}).get("local_path")
        if local_path and os.path.exists(local_path):
            # embed PDF as base64 iframe
            try:
                with open(local_path, "rb") as f:
                    data = f.read()
                import base64
                b64 = base64.b64encode(data).decode("utf-8")
                pdf_display = f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="500px"></iframe>'
                st.components.v1.html(pdf_display, height=520)
            except Exception:
                st.warning("PDF preview failed to render.")
        else:
            st.info("No PDF file stored locally for preview.")

        st.markdown("---")
        # Delete document button
        if st.button(f"🗑️ Delete '{selected}'"):
            # remove from store and rebuild chroma
            try:
                st.session_state.document_store.pop(selected, None)
                st.session_state.uploaded_docs.remove(selected)
                st.session_state.text_store.pop(selected, None)
                save_document_store(st.session_state.document_store)
                # rebuild chroma
                with st.spinner("Rebuilding embeddings after delete..."):
                    rebuild_chroma_from_store(st.session_state.document_store)
                st.success(f"Deleted '{selected}' and rebuilt DB.")
                # rerun to refresh UI
                raise RerunException(RerunData())
            except Exception as e:
                st.error(f"Delete failed: {e}")
                traceback.print_exc()

    else:
        st.info("No documents yet. Upload or use URL to ingest.")

st.markdown("---")

# Main layout: left = ingest, right = chat
col1, col2 = st.columns([1, 2])

# --------------------------
# Ingest panel (multi-file)
# --------------------------
with col1:
    st.header("📥 Ingest Documents (drag & drop)")

    uploaded_files = st.file_uploader("Upload files (.pdf, .txt, .docx)", type=["pdf", "txt", "docx"], accept_multiple_files=True)
    url_input = st.text_input("Or enter PDF URL (single)")

    # Button toggles running state and uses rerun pattern
    button_text = "⏳ Running..." if st.session_state.ingest_running else "Ingest"
    clicked = st.button(button_text, disabled=st.session_state.ingest_running)

    if clicked and not st.session_state.ingest_running:
        st.session_state.ingest_running = True
        raise RerunException(RerunData())

    if st.session_state.ingest_running:
        try:
            # Prepare list of files to process
            files_to_process = []

            # handle uploads (multiple)
            if uploaded_files:
                for up in uploaded_files:
                    # write to temp path
                    tmp_path = tempfile.NamedTemporaryFile(delete=False, suffix=Path(up.name).suffix).name
                    with open(tmp_path, "wb") as f:
                        f.write(up.read())
                    files_to_process.append((up.name, tmp_path))
            # handle single URL
            if url_input and url_input.strip():
                tmp = download_pdf(url_input.strip())
                files_to_process.append((url_input.strip(), tmp))

            if not files_to_process:
                st.error("No files or URL provided.")
                st.session_state.ingest_running = False
                raise RerunException(RerunData())

            overall = st.progress(0)
            total_files = len(files_to_process)
            for idx, (name, path) in enumerate(files_to_process, start=1):
                st.info(f"Ingesting {name} ({idx}/{total_files})")
                # 1) extract text
                text = extract_text_from_doc(path)
                # 2) if empty, run OCR automatically (Option A)
                if not text.strip():
                    if OCR_AVAILABLE:
                        st.info("No text extracted — running OCR...")
                        ocr_text = ocr_pdf(path)
                        if ocr_text.strip():
                            text = ocr_text
                        else:
                            st.warning("OCR produced no text.")
                    else:
                        st.warning("No text extracted and OCR not available.")
                # 3) store local_path for PDF viewer convenience
                meta = {
                    "text": text,
                    "source": name,
                    "ingested_at": datetime.utcnow().isoformat() + "Z",
                    "local_path": path
                }
                st.session_state.document_store[name] = meta
                st.session_state.text_store[name] = text
                if name not in st.session_state.uploaded_docs:
                    st.session_state.uploaded_docs.append(name)
                save_document_store(st.session_state.document_store)
                # 4) ingest with progress
                p = st.progress(0)
                ingest_text(text, name, st_progress=p)
                overall.progress(int((idx / total_files) * 100))

            overall.progress(100)
            st.success("All files ingested.")
        except Exception as e:
            st.error(f"Ingest failed: {e}")
            traceback.print_exc()

        # reset and rerun UI
        st.session_state.ingest_running = False
        raise RerunException(RerunData())

# --------------------------
# Chat panel (with streaming)
# --------------------------
with col2:
    st.header("💬 Ask your documents")

    scope_options = ["ALL"] + st.session_state.uploaded_docs
    scope = st.selectbox("Query scope", scope_options)

    question = st.text_input("Ask a question")
    ask_btn = st.button("Ask")

    if ask_btn and question.strip():
        try:
            collection = MASTER_COLLECTION if scope == "ALL" else per_doc_collection(scope)
            db = get_collection(collection)

            docs = db.similarity_search(question, k=TOP_K)
            context = "\n\n".join(d.page_content for d in docs)

            prompt = f"""You are a helpful assistant. Use ONLY the context below to answer precisely.

Context:
{context}

Question: {question}
"""

            # show spinner while LLM computing full answer
            with st.spinner("🧠 Generating answer..."):
                full_answer = generate_answer(prompt)

            # streaming placeholder
            placeholder = st.empty()
            streamed = stream_answer_words(full_answer, placeholder)

            # append to chat history
            st.session_state.chat.append(("You", question))
            st.session_state.chat.append(("Assistant", streamed))

        except Exception as e:
            st.error(f"Query failed: {e}")
            traceback.print_exc()

    # display chat history
    for role, msg in reversed(st.session_state.chat):
        st.markdown(f"**{role}:** {msg}")

