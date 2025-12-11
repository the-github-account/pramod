# app.py — Cleaned + Modernized Version (UI + CLI + Medical Parser Integration)

import os
import sys
import glob
import base64
import tempfile
import traceback
from pathlib import Path

import streamlit as st
from streamlit.runtime.scriptrunner import RerunException, RerunData

from config import DOC_TYPES, TYPE_INSTRUCTIONS, MASTER_COLLECTION, TOP_K
from store import load_document_store, save_document_store
from ingestion import extract_text_from_file, download_pdf
from db import ingest_text, get_collection, per_doc_collection
from llm import generate_answer, stream_answer_words
from medical_parser import parse_medical_pdf
from financial_parser import parse_financial_document


# ----------------------------------------
# CLI INGESTION MODE
# ----------------------------------------
def run_cli_ingest(doc_type, path_glob, force_mode):
    print("=======================================")
    print("🚀 CLI INGEST MODE")
    print("=======================================")
    print(f"Document type : {doc_type}")
    print(f"Path pattern  : {path_glob}")
    print(f"Force mode    : {force_mode}")
    print("")

    store = load_document_store()
    files = sorted(glob.glob(path_glob))

    if not files:
        print("❌ No files found. Check your path or quotes.")
        sys.exit(1)

    print(f"📥 Found {len(files)} files")

    for path in files:
        name = os.path.basename(path)

        # Handle re-ingest
        if name in store and not force_mode:
            print(f"⏭ Skipping {name} (already ingested)")
            continue
        elif name in store and force_mode:
            print(f"🔄 Re-ingesting {name} (force mode enabled)")
            store.pop(name, None)

        print(f"\n➡ Processing {name}")

        # Extract text for embeddings
        text = extract_text_from_file(path, doc_type)

        # Structured parsing
        structured = None
        ext = Path(path).suffix.lower()
        if doc_type.lower() == "medical" and ext == ".pdf":
            structured = parse_medical_pdf(path)
        elif doc_type.lower() == "financial" and ext == ".pdf":
            structured = parse_financial_document(path)

        # Save metadata into document store
        meta = {
            "text": text,
            "source": name,
            "local_path": path,
            "doc_type": doc_type,
            "structured": structured,
            "ingested": True,
        }

        store[name] = meta
        save_document_store(store)

        print("🧠 Embedding with Chroma...")
        ingest_text(text, name, doc_type=doc_type)

        print(f"✅ Done: {name}")

    print("\n🎉 All documents processed successfully!")
    sys.exit(0)


# ----------------------------------------
# CHECK FOR CLI CALL
# ----------------------------------------
if "--cli" in sys.argv:
    try:
        if "--type" not in sys.argv or "--path" not in sys.argv:
            print("Usage:")
            print("python app.py --cli [--force] --type <Medical|Financial|General|Technical|Legal> --path \"folder/*.pdf\"")
            sys.exit(1)

        doc_type = sys.argv[sys.argv.index("--type") + 1]
        path_glob = sys.argv[sys.argv.index("--path") + 1]
        force_mode = ("--force" in sys.argv)

        run_cli_ingest(doc_type, path_glob, force_mode)

    except Exception as e:
        print(f"❌ CLI Error: {e}")
        traceback.print_exc()
        sys.exit(1)


# ----------------------------------------
# STREAMLIT APP UI
# ----------------------------------------
st.set_page_config(page_title="Modular RAG", layout="wide")
st.title("📚 Modular RAG — UI + CLI (with --force)")

if "document_store" not in st.session_state:
    st.session_state.document_store = load_document_store()

if "uploaded_docs" not in st.session_state:
    st.session_state.uploaded_docs = list(st.session_state.document_store.keys())

if "text_store" not in st.session_state:
    st.session_state.text_store = {
        k: st.session_state.document_store[k]["text"]
        for k in st.session_state.uploaded_docs
        if "text" in st.session_state.document_store[k]
    }

if "chat" not in st.session_state:
    st.session_state.chat = []

if "ingest_running" not in st.session_state:
    st.session_state.ingest_running = False


tabs = st.tabs(["📥 Ingest", "📄 Documents", "💬 Chat"])


# ----------------------------------------
# INGEST TAB
# ----------------------------------------
with tabs[0]:
    st.header("Ingest documents")

    with st.form("ingest_form", clear_on_submit=False):
        doc_type = st.selectbox("Document type", DOC_TYPES, index=0, key="ingest_doc_type")
        files = st.file_uploader("Upload files", accept_multiple_files=True, type=["pdf", "txt", "docx"], key="ingest_files")
        url = st.text_input("Or PDF URL", key="ingest_url")
        submit = st.form_submit_button("Ingest", key="ingest_submit")

    if submit:
        st.session_state.ingest_running = True
        raise RerunException(RerunData())

    if st.session_state.ingest_running:
        try:
            items = []

            # Local uploads
            if files:
                for f in files:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=Path(f.name).suffix).name
                    with open(tmp, "wb") as w:
                        w.write(f.read())
                    items.append((f.name, tmp))

            # URL ingestion
            if url.strip():
                tmp = download_pdf(url.strip())
                items.append((url.strip(), tmp))

            if not items:
                st.error("No files/URL provided.")
                st.session_state.ingest_running = False
                raise RerunException(RerunData())

            progress = st.progress(0)
            total = len(items)

            for i, (name, path) in enumerate(items, start=1):

                if name in st.session_state.document_store:
                    st.warning(f"⏭ Skipping {name} — already ingested")
                    progress.progress(int(i / total * 100))
                    continue

                st.write(f"➡ Processing **{name}** as _{doc_type}_")

                # Extract text
                text = extract_text_from_file(path, doc_type)

                # Structured
                structured = None
                ext = Path(path).suffix.lower()
                if doc_type == "Medical" and ext == ".pdf":
                    structured = parse_medical_pdf(path)
                elif doc_type == "Financial" and ext == ".pdf":
                    structured = parse_financial_document(path)

                meta = {
                    "text": text,
                    "source": name,
                    "local_path": path,
                    "doc_type": doc_type,
                    "structured": structured,
                    "ingested": True,
                }

                st.session_state.document_store[name] = meta
                st.session_state.text_store[name] = text
                st.session_state.uploaded_docs.append(name)

                save_document_store(st.session_state.document_store)

                p = st.progress(0)
                ingest_text(text, name, doc_type=doc_type, st_progress=p)

                progress.progress(int(i / total * 100))

            st.success("🎉 Ingestion complete!")

        except Exception as e:
            st.error(f"Ingest error: {e}")
            traceback.print_exc()

        st.session_state.ingest_running = False
        raise RerunException(RerunData())


# ----------------------------------------
# DOCUMENTS TAB
# ----------------------------------------
with tabs[1]:
    st.header("Documents")

    filter_type = st.selectbox("Filter by type", ["All Types"] + DOC_TYPES, key="docs_filter_type")

    docs_list = (
        st.session_state.uploaded_docs
        if filter_type == "All Types"
        else [d for d in st.session_state.uploaded_docs if st.session_state.document_store[d]["doc_type"] == filter_type]
    )

    selected = st.selectbox("Select document", docs_list if docs_list else ["(none)"], key="docs_select_doc")

    if selected != "(none)":
        meta = st.session_state.document_store[selected]

        st.subheader("Extracted text")
        txt = meta.get("text", "")
        st.write((txt[:1500] + "...") if len(txt) > 1500 else txt)

        st.subheader("Structured data")
        st.json(meta.get("structured"))

        st.subheader("PDF Viewer")
        local_path = meta.get("local_path")
        if local_path and os.path.exists(local_path):
            with open(local_path, "rb") as f:
                pdf_b64 = base64.b64encode(f.read()).decode()
            iframe = f'<iframe src="data:application/pdf;base64,{pdf_b64}" width="100%" height="600px"></iframe>'
            st.components.v1.html(iframe, height=620)
        else:
            st.info("No PDF to preview.")

        if st.button("🗑 Delete document", key="docs_delete_btn"):
            st.session_state.document_store.pop(selected, None)
            st.session_state.uploaded_docs.remove(selected)
            st.session_state.text_store.pop(selected, None)
            save_document_store(st.session_state.document_store)
            st.success("Deleted.")
            raise RerunException(RerunData())


# ----------------------------------------
# CHAT TAB
# ----------------------------------------
with tabs[2]:
    st.header("Chat")

    type_filter = st.selectbox("Filter by type", ["All Types"] + DOC_TYPES, key="chat_filter_type")

    query_docs = (
        st.session_state.uploaded_docs
        if type_filter == "All Types"
        else [d for d in st.session_state.uploaded_docs if st.session_state.document_store[d]["doc_type"] == type_filter]
    )

    scope = st.selectbox("Query scope", ["ALL"] + query_docs, key="chat_query_scope")

    question = st.text_input("Your question", key="chat_question")
    ask = st.button("Ask", key="chat_ask_btn")

    if ask and question.strip():
        try:
            col = (
                get_collection(MASTER_COLLECTION)
                if scope == "ALL"
                else get_collection(per_doc_collection(scope))
            )

            docs = col.similarity_search(question, k=TOP_K)
            context = "\n\n".join(d.page_content for d in docs)

            selected_type = (
                st.session_state.document_store[scope]["doc_type"]
                if scope != "ALL"
                else type_filter
            )

            if selected_type == "All Types":
                selected_type = "General"

            # prepend additional context if available
            extra_instr = TYPE_INSTRUCTIONS.get(selected_type, TYPE_INSTRUCTIONS["General"])
            structured = (
                st.session_state.document_store[scope].get("structured")
                if scope != "ALL"
                else None
            )

            if structured and "summary" in structured:
                context = structured["summary"] + "\n\n" + context

            prompt = f"""
Document type: {selected_type}

Instructions:
{extra_instr}

Context:
{context}

Question: {question}
"""

            with st.spinner("Thinking..."):
                answer = generate_answer(prompt)

            placeholder = st.empty()
            stream_answer_words(answer, placeholder)

            st.session_state.chat.append(("You", question))
            st.session_state.chat.append(("Assistant", answer))

        except Exception as e:
            st.error(f"Chat error: {e}")
            traceback.print_exc()

    st.subheader("Chat History")
    for role, msg in reversed(st.session_state.chat[-40:]):
        st.markdown(f"**{role}:** {msg}")

