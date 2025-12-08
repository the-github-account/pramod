import os
import tempfile
import hashlib
import requests
import pdfplumber
import streamlit as st

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.vectorstores import Chroma
from langchain.llms.ollama import Ollama

# ---------- CONFIG ----------
CHROMA_DIR = "chroma_db"
COLLECTION_NAME = "streamlit_pdf_rag"
EMBED_MODEL = "mxbai-embed-large"   # change if needed
LLM_MODEL = "llama3.1"              # change if needed
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
TOP_K = 4

os.makedirs(CHROMA_DIR, exist_ok=True)

# ---------- HELPERS ----------
def sha256_of_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def download_pdf_from_url(url: str) -> str:
    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    with open(tmp.name, "wb") as f:
        for chunk in resp.iter_content(1024 * 32):
            f.write(chunk)
    return tmp.name

def extract_text_from_pdf(path: str) -> str:
    text = ""
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return text

def chunk_text(text: str):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )
    return splitter.split_text(text)

def get_embedding_client():
    return OllamaEmbeddings(model=EMBED_MODEL)

def get_or_create_db(embedding_fn):
    # Use same collection_name and persist_directory to persist between runs
    try:
        db = Chroma(collection_name=COLLECTION_NAME, embedding_function=embedding_fn, persist_directory=CHROMA_DIR)
    except Exception:
        # fall back to creating new
        db = None

    if db is None:
        # If Chroma.from_texts is needed to bootstrap, create an empty collection by adding a tiny doc
        db = Chroma.from_texts(["__init__"], embedding=embedding_fn, collection_name=COLLECTION_NAME, persist_directory=CHROMA_DIR)
    return db

def ingest_text_to_db(text: str, metadata: dict):
    embedding_fn = get_embedding_client()
    db = get_or_create_db(embedding_fn)
    chunks = chunk_text(text)
    # attach metadata to each chunk
    metadatas = [metadata.copy() for _ in chunks]
    # Save (Chroma.from_texts returns new collection; some Chroma wrappers support add_texts)
    try:
        # Many langchain-community Chroma implementations have add_texts
        db.add_texts(chunks, metadatas=metadatas)
    except Exception:
        # fallback: create new collection merged (will overwrite or create)
        db = Chroma.from_texts(chunks, embedding=embedding_fn, collection_name=COLLECTION_NAME, persist_directory=CHROMA_DIR)
    return db

def query_db_and_answer(question: str):
    embedding_fn = get_embedding_client()
    db = get_or_create_db(embedding_fn)
    docs = db.similarity_search(question, k=TOP_K)
    context = "\n\n".join([d.page_content for d in docs])
    prompt = f"""You are a helpful assistant. Use the context below to answer the question precisely.

Context:
{context}

Question: {question}
"""
    llm = Ollama(model=LLM_MODEL)
    resp = llm(prompt)
    return resp, docs

# ---------- STREAMLIT UI ----------
st.set_page_config(page_title="PDF RAG Chat (Ollama + Chroma)", layout="wide")

st.title("📚 PDF RAG Chat — Ollama + Chroma (Streamlit)")

col1, col2 = st.columns([1, 2])

with col1:
    st.header("Ingest PDF")
    uploaded_file = st.file_uploader("Upload a PDF", type=["pdf"])
    pdf_url = st.text_input("Or enter a PDF URL (http/https)", "")
    ingest_button = st.button("Ingest PDF")

    st.markdown("---")
    st.write("Chroma DB directory:")
    st.code(CHROMA_DIR)

with col2:
    st.header("Chat with your PDFs")
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []  # list of (user, bot) pairs
    if "last_ingested" not in st.session_state:
        st.session_state.last_ingested = None

    question = st.text_input("Ask a question about ingested PDFs:")
    ask_button = st.button("Ask")

    if ask_button and question:
        with st.spinner("Searching the vector DB and querying the LLM..."):
            answer, docs = query_db_and_answer(question)
        st.session_state.chat_history.append(("You", question))
        st.session_state.chat_history.append(("Assistant", answer))

    # Display chat history
    for speaker, text in st.session_state.chat_history[::-1]:
        if speaker == "You":
            st.markdown(f"**{speaker}:** {text}")
        else:
            st.markdown(f"**{speaker}:** {text}")

# ---------- INGEST HANDLING ----------
if ingest_button:
    try:
        if uploaded_file is None and not pdf_url:
            st.error("Please upload a PDF file or enter a PDF URL.")
        else:
            if uploaded_file:
                content = uploaded_file.read()
                file_hash = sha256_of_bytes(content)
                tmp_path = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf").name
                with open(tmp_path, "wb") as f:
                    f.write(content)
                pdf_path = tmp_path
                metadata = {"source": uploaded_file.name, "id": file_hash}
            else:
                # download from url
                st.info("Downloading PDF from URL...")
                pdf_path = download_pdf_from_url(pdf_url)
                with open(pdf_path, "rb") as f:
                    content = f.read()
                file_hash = sha256_of_bytes(content)
                metadata = {"source": pdf_url, "id": file_hash}

            st.info("Extracting text from PDF...")
            text = extract_text_from_pdf(pdf_path)
            if not text.strip():
                st.warning("No text was extracted. If this is a scanned PDF, enable OCR (not implemented here).")
            else:
                st.info("Chunking & creating embeddings (this may take a little)...")
                db = ingest_text_to_db(text, metadata)
                st.success(f"Ingested PDF into Chroma collection: {COLLECTION_NAME}")
                st.session_state.last_ingested = metadata
    except Exception as e:
        st.exception(e)

