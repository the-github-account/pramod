# app.py — CLI-first architecture with patient pivot trend view & meaning/impact display
import os
import sys
import glob
import tempfile
import traceback
from collections import defaultdict

# safe imports for optional project modules
try:
    from config import DOC_TYPES, TYPE_INSTRUCTIONS, MASTER_COLLECTION, TOP_K
except Exception:
    # sensible defaults if config not present
    DOC_TYPES = ["Medical", "Financial", "General"]
    TYPE_INSTRUCTIONS = {"General": "Answer from the document."}
    MASTER_COLLECTION = "master"
    TOP_K = 3

from store import load_document_store, save_document_store
from ingestion import extract_text_from_file, download_pdf
from db import ingest_text, get_collection, per_doc_collection
from medical_parser import parse_medical_pdf, extract_patient_info, tableize
try:
    from financial_parser import parse_financial_document
except Exception:
    def parse_financial_document(x): return None

# optional LLM helpers (use if available)
try:
    from llm import generate_answer, stream_answer_words
except Exception:
    def generate_answer(prompt: str):
        # fallback minimal response
        return "LLM not available."

    def stream_answer_words(answer, placeholder):
        try:
            placeholder.write(answer)
        except Exception:
            pass

# ================================================================
#                           CLI INGEST
# ================================================================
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
        print("❌ No files found. Check your path.")
        sys.exit(1)

    print(f"📥 Found {len(files)} files")

    for path in files:
        name = os.path.basename(path)

        if name in store and not force_mode:
            print(f"⏭ Skipping {name} (already ingested)")
            continue
        elif name in store and force_mode:
            print(f"🔄 Re-ingesting {name}")
            store.pop(name, None)

        print(f"\n➡ Processing {name}")

        text = extract_text_from_file(path, doc_type=doc_type)
        if not text.strip():
            print("⚠️ WARNING: No selectable text extracted; OCR fallback not available in CLI ingest.")

        structured = None
        patient_meta = {}

        if doc_type.lower() == "medical":
            # parse_medical_pdf accepts path or raw text
            structured = parse_medical_pdf(path) if os.path.exists(path) else parse_medical_pdf(text)
            patient_meta = extract_patient_info(structured)

        elif doc_type.lower() == "financial":
            structured = parse_financial_document(text)

        meta = {
            "text": text,
            "source": name,
            "local_path": path,
            "doc_type": doc_type,
            "structured": structured,
            "patient": patient_meta,
            "ingested": True,
        }

        store[name] = meta
        save_document_store(store)

        print("🧠 Embedding with Chroma…")
        try:
            ingest_text(text, name, doc_type=doc_type)
        except Exception as e:
            print(f"⚠️ Embedding failed for {name}: {e}")

        print(f"✅ Done: {name}")

    print("\n🎉 All documents processed successfully!")
    sys.exit(0)


# ================================================================
#                EARLY EXIT IF RUNNING CLI MODE
# ================================================================
if "--cli" in sys.argv:
    try:
        if "--type" not in sys.argv or "--path" not in sys.argv:
            print("Usage: python app.py --cli [--force] --type Medical --path \"folder/*.pdf\"")
            sys.exit(1)

        doc_type = sys.argv[sys.argv.index("--type") + 1]
        path_glob = sys.argv[sys.argv.index("--path") + 1]
        force_mode = "--force" in sys.argv

        run_cli_ingest(doc_type, path_glob, force_mode)

    except Exception as e:
        print(f"❌ CLI Error: {e}")
        traceback.print_exc()
        sys.exit(1)


# ================================================================
#        STREAMLIT IMPORTS (Loaded Only After CLI Exit)
# ================================================================
import streamlit as st
from streamlit.runtime.scriptrunner import RerunException, RerunData
import pandas as pd

# ================================================================
#                   STREAMLIT STATE INIT
# ================================================================
if "document_store" not in st.session_state:
    st.session_state.document_store = load_document_store()

if "uploaded_docs" not in st.session_state:
    st.session_state.uploaded_docs = list(st.session_state.document_store.keys())

if "text_store" not in st.session_state:
    st.session_state.text_store = {
        k: st.session_state.document_store[k].get("text", "")
        for k in st.session_state.uploaded_docs
    }

if "chat" not in st.session_state:
    st.session_state.chat = []

if "ingest_running" not in st.session_state:
    st.session_state.ingest_running = False

st.set_page_config(page_title="Modular RAG", layout="wide")
st.title("📚 Modular RAG — UI + CLI (with --force)")

tabs = st.tabs(["📥 Ingest", "🧑‍⚕️ Patients", "💬 Chat"])

# -------------------------------
# INGEST TAB (UI)
# -------------------------------
with tabs[0]:
    st.header("Ingest documents")

    with st.form("ingest_form", clear_on_submit=False):
        doc_type = st.selectbox("Document type", DOC_TYPES, index=0, key="ingest_doc_type")
        files = st.file_uploader("Upload files (pdf/txt/docx)", accept_multiple_files=True, type=["pdf", "txt", "docx"], key="ingest_files")
        url = st.text_input("Or PDF URL", key="ingest_url")
        submit = st.form_submit_button("Ingest", key="ingest_submit")

    if submit and not st.session_state.ingest_running:
        st.session_state.ingest_running = True
        raise RerunException(RerunData())

    if st.session_state.ingest_running:
        try:
            items = []

            if files:
                for f in files:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(f.name)[1]).name
                    with open(tmp, "wb") as w:
                        w.write(f.read())
                    items.append((f.name, tmp))

            if url.strip():
                tmp = download_pdf(url.strip())
                items.append((url.strip(), tmp))

            if not items:
                st.error("No files/URL provided.")
                st.session_state.ingest_running = False
                raise RerunException(RerunData())

            overall = st.progress(0)
            total = len(items)

            for i, (name, path) in enumerate(items, start=1):

                if name in st.session_state.document_store:
                    st.warning(f"⏭ Skipping {name} — already ingested")
                    overall.progress(int(i/total * 100))
                    continue

                st.write(f"➡ Processing **{name}** as _{doc_type}_")

                text = extract_text_from_file(path, doc_type=doc_type)
                if not text.strip():
                    st.info("No text extracted — file may be scanned.")

                structured = None
                if doc_type == "Medical":
                    structured = parse_medical_pdf(path) if os.path.exists(path) else parse_medical_pdf(text)
                elif doc_type == "Financial":
                    structured = parse_financial_document(text)

                patient_meta = extract_patient_info(structured) if structured else {}

                meta = {
                    "text": text,
                    "source": name,
                    "local_path": path,
                    "doc_type": doc_type,
                    "structured": structured,
                    "patient": patient_meta,
                    "ingested": True,
                }

                st.session_state.document_store[name] = meta
                st.session_state.text_store[name] = text
                if name not in st.session_state.uploaded_docs:
                    st.session_state.uploaded_docs.append(name)

                save_document_store(st.session_state.document_store)

                p = st.progress(0)
                try:
                    ingest_text(text, name, doc_type=doc_type, st_progress=p)
                except Exception:
                    # fallback: try without progress object
                    try:
                        ingest_text(text, name, doc_type=doc_type)
                    except Exception as e:
                        st.warning(f"Embedding failed: {e}")

                overall.progress(int(i/total * 100))

            st.success("🎉 Ingestion complete!")

        except Exception as e:
            st.error(f"Ingest error: {e}")
            traceback.print_exc()

        st.session_state.ingest_running = False
        raise RerunException(RerunData())


# -------------------------------
# PATIENTS TAB (Pivot Trend View)
# -------------------------------
with tabs[1]:
    st.header("Patient Report Trends (Pivot View)")

    # Group reports by normalized patient_name
    patient_map = defaultdict(list)
    for name in st.session_state.uploaded_docs:
        meta = st.session_state.document_store.get(name, {})
        if meta.get("doc_type") != "Medical":
            continue
        structured = meta.get("structured")
        if not structured:
            continue
        patient = meta.get("patient", {}).get("patient_name", "unknown")
        patient_map[patient].append(meta)

    patients = sorted(patient_map.keys())
    if not patients:
        st.info("No medical patient data available.")
    else:
        selected = st.selectbox("Select patient", patients)

        if selected:
            rows = []
            for meta in patient_map[selected]:
                date = meta.get("patient", {}).get("report_date")
                year = None
                if date:
                    try:
                        year = str(date).split("-")[0]
                    except Exception:
                        year = None
                tables = tableize(meta.get("structured", {}))
                for section, tests in tables.items():
                    for t in tests:
                        # unit handling: if unit present, append to test name
                        unit = (t.get("Unit") or t.get("unit") or "").strip()
                        display_name = t.get("DisplayName") or t.get("Test")
                        test_name = f"{display_name} ({unit})" if unit else display_name

                        raw_value = t.get("Value")
                        numeric_value = None
                        if raw_value is not None:
                            try:
                                numeric_value = float(str(raw_value).replace("L", "").replace("H", "").strip())
                            except Exception:
                                numeric_value = None

                        rows.append({
                            "Test": test_name,
                            "Value": numeric_value,
                            "Year": year,
                            "Date": date,
                            "Flag": t.get("Flag") or t.get("flag"),
                            "Meaning": t.get("Meaning") or t.get("meaning"),
                            "Impact": t.get("Impact") or t.get("impact"),
                            "MeaningSource": t.get("MeaningSource") or t.get("meaning_source")
                        })

            df = pd.DataFrame(rows)
            if df.empty:
                st.warning("No structured data found for this patient.")
            else:
                # pivot: index=Test, columns=Year, values=Value (last entry kept)
                pivot = df.pivot_table(index="Test", columns="Year", values="Value", aggfunc="last")
                pivot = pivot.reset_index().sort_values("Test")

                # latest year flag
                years = [c for c in pivot.columns if c != "Test"]
                latest_year = None
                try:
                    candidate_years = [y for y in df["Year"].dropna().unique()]
                    if candidate_years:
                        latest_year = max(candidate_years)
                except Exception:
                    latest_year = None

                if latest_year:
                    latest_flag_df = df[df["Year"] == latest_year][["Test", "Flag", "Meaning", "Impact", "MeaningSource"]].drop_duplicates(subset=["Test"])
                    pivot = pivot.merge(latest_flag_df, on="Test", how="left")
                    pivot = pivot.rename(columns={"Flag": f"Flag ({latest_year})"})

                st.subheader(f"Trend Overview — Latest Flag Year: {latest_year}")
                st.dataframe(pivot, use_container_width=True)

                st.markdown("### Test explanations (latest)")
                if latest_year:
                    for _, row in latest_flag_df.iterrows():
                        flag_display = row.get("Flag", "")
                        emoji_flag = ""
                        if flag_display == "HIGH":
                            emoji_flag = "🔴 HIGH"
                        elif flag_display == "LOW":
                            emoji_flag = "🔵 LOW"
                        elif flag_display == "NORMAL":
                            emoji_flag = "🟢 NORMAL"
                        st.markdown(f"**{row['Test']}** — {emoji_flag}")
                        st.write(f"- **Meaning:** {row.get('Meaning','')}")
                        st.write(f"- **Impact:** {row.get('Impact','')}")
                        src = row.get("MeaningSource")
                        if src and src != "ref":
                            st.caption(f"Meaning source: {src}")

# -------------------------------
# CHAT TAB
# -------------------------------
with tabs[2]:
    st.header("Chat")

    type_filter = st.selectbox("Filter by type", ["All Types"] + DOC_TYPES, key="chat_filter_type")

    if type_filter == "All Types":
        query_docs = st.session_state.uploaded_docs
    else:
        query_docs = [
            d for d in st.session_state.uploaded_docs
            if st.session_state.document_store[d]["doc_type"] == type_filter
        ]

    scope = st.selectbox("Query scope", ["ALL"] + query_docs, key="chat_query_scope")

    question = st.text_input("Your question", key="chat_question")
    ask = st.button("Ask", key="chat_ask_btn")

    if ask and question.strip():
        try:
            if scope == "ALL":
                col = get_collection(MASTER_COLLECTION)
            else:
                col = get_collection(per_doc_collection(scope))

            docs = col.similarity_search(question, k=TOP_K)
            context = "\n\n".join(d.page_content for d in docs)

            selected_type = (
                st.session_state.document_store[scope]["doc_type"]
                if scope != "ALL" else type_filter
            )
            if selected_type == "All Types":
                selected_type = "General"

            extra_instr = TYPE_INSTRUCTIONS.get(selected_type, TYPE_INSTRUCTIONS.get("General", ""))

            if scope != "ALL":
                structured = st.session_state.document_store[scope].get("structured")
                if structured and structured.get("summary"):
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
            try:
                stream_answer_words(answer, placeholder)
            except Exception:
                placeholder.write(answer)

            st.session_state.chat.append(("You", question))
            st.session_state.chat.append(("Assistant", answer))

        except Exception as e:
            st.error(f"Chat error: {e}")
            traceback.print_exc()

    st.subheader("Chat History")
    for role, msg in reversed(st.session_state.chat[-40:]):
        st.markdown(f"**{role}:** {msg}")

