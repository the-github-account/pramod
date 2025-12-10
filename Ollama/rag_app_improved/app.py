# app.py - Streamlit UI + CLI ingest with styled medical/financial summaries (both DataFrame styling and HTML export)
import os
import sys
import glob
import base64
import tempfile
import traceback
import io
import pandas as pd
import numpy as np
import json
import time

import streamlit as st
from streamlit.runtime.scriptrunner import RerunException, RerunData

from config import DOC_TYPES, TYPE_INSTRUCTIONS, MASTER_COLLECTION, TOP_K
from store import load_document_store, save_document_store
from ingestion import extract_text_from_file, ocr_pdf, download_pdf
from db import ingest_text, get_collection, per_doc_collection
from llm import generate_answer, stream_answer_words
from medical_parser import parse_medical_report
from financial_parser import parse_financial_document

# -----------------------------
# Helpers for presentation
# -----------------------------

def color_flag_row(flag):
    """Return a CSS background color for a medical flag value."""
    if flag is None:
        return ''
    f = str(flag).upper()
    if f == 'HIGH' or f == 'LOW':
        return 'background-color: #ffcccc'  # light red
    if f == 'NORMAL':
        return 'background-color: #ccffcc'  # light green
    if f == 'BORDERLINE' or f == 'SLIGHTLY LOW' or f == 'SLIGHTLY HIGH':
        return 'background-color: #fff2cc'  # light yellow
    return ''


#def style_medical_df(df: pd.DataFrame) -> pd.io.formats.style.Styler:
def style_medical_df(df: pd.DataFrame):
    """Return a pandas Styler with color-coded rows based on 'flag' column."""
    def _row_style(row):
        return [color_flag_row(row.get('flag'))] * len(row)
    styler = df.style.apply(_row_style, axis=1)
    # format numeric values nicely
    for col in ['value', 'ref_low', 'ref_high']:
        if col in df.columns:
            styler = styler.format({col: '{:.2f}'.format})
    return styler


def html_table_from_df(df: pd.DataFrame, title="Table") -> str:
    """Create an HTML snippet for a DataFrame with inline CSS for colors based on flag."""
    def row_color(flag):
        if pd.isna(flag):
            return ''
        f = str(flag).upper()
        if f == 'HIGH' or f == 'LOW':
            return 'background:#ffcccc;'
        if f == 'NORMAL':
            return 'background:#ccffcc;'
        if f == 'BORDERLINE' or f == 'SLIGHTLY LOW' or f == 'SLIGHTLY HIGH':
            return 'background:#fff2cc;'
        return ''

    header_style = 'background:#2b6cb0;color:white;padding:8px;text-align:left;'
    td_style = 'padding:6px;border-bottom:1px solid #ddd;text-align:left;'

    html = f"<h3 style='font-family:Inter, system-ui;'> {title} </h3>"
    html += '<table style="border-collapse:collapse;width:100%;font-family:Inter, system-ui;">'
    # header
    html += '<tr>'
    for col in df.columns:
        html += f"<th style=\"{header_style}\">{col}</th>"
    html += '</tr>'
    # rows
    for _, r in df.iterrows():
        rowstyle = row_color(r.get('flag'))
        html += f"<tr style='{rowstyle}'>"
        for col in df.columns:
            val = r[col]
            if pd.isna(val):
                val = ''
            html += f"<td style=\"{td_style}\">{val}</td>"
        html += '</tr>'
    html += '</table>'
    return html


def make_presentable_medical_summary(structured: dict) -> (str, pd.DataFrame):
    """Return markdown summary and DataFrame for medical structured data."""
    tests = structured.get('tests', [])
    summary_text = structured.get('summary', '')
    disclaimer = structured.get('disclaimer', '')

    # Build dataframe
    if tests:
        df = pd.DataFrame(tests)
        # normalize columns
        for c in ['unit', 'ref_low', 'ref_high', 'flag']:
            if c not in df.columns:
                df[c] = np.nan
        # reorder
        cols = ['test', 'value', 'unit', 'ref_low', 'ref_high', 'flag']
        df = df[[c for c in cols if c in df.columns]]
    else:
        df = pd.DataFrame(columns=['test', 'value', 'unit', 'ref_low', 'ref_high', 'flag'])

    return summary_text, disclaimer, df


# -----------------------------
# CLI ingestion (with --cli and --force support)
# -----------------------------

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

        if name in store and not force_mode:
            print(f"⏭ Skipping {name} (already ingested)")
            continue
        elif name in store and force_mode:
            print(f"🔄 Re-ingesting {name} (force mode enabled)")
            store.pop(name, None)

        print(f"\n➡ Processing {name}")

        text = extract_text_from_file(path)
        if not text.strip():
            print("🔍 Running OCR...")
            text = ocr_pdf(path)

        structured = None
        if doc_type.lower() == 'medical':
            structured = parse_medical_report(text)
        elif doc_type.lower() == 'financial':
            structured = parse_financial_document(text)

        meta = {
            'text': text,
            'source': name,
            'local_path': path,
            'doc_type': doc_type,
            'structured': structured,
            'ingested': True,
        }

        store[name] = meta
        save_document_store(store)

        print('🧠 Embedding with Chroma...')
        ingest_text(text, name, doc_type=doc_type)

        print(f'✅ Done: {name}')

    print('\n🎉 All documents processed successfully!')
    sys.exit(0)


# -----------------------------
# CLI entry
# -----------------------------
if '--cli' in sys.argv:
    try:
        if '--type' not in sys.argv or '--path' not in sys.argv:
            print('Usage: python app.py --cli [--force] --type <Medical|Financial|General> --path "folder/*.pdf"')
            sys.exit(1)
        doc_type = sys.argv[sys.argv.index('--type') + 1]
        path_glob = sys.argv[sys.argv.index('--path') + 1]
        force_mode = ('--force' in sys.argv)
        run_cli_ingest(doc_type, path_glob, force_mode)
    except Exception as e:
        print('❌ CLI Error:', e)
        traceback.print_exc()
        sys.exit(1)

# -----------------------------
# Streamlit UI
# -----------------------------

# initialize session
if 'document_store' not in st.session_state:
    st.session_state.document_store = load_document_store()

if 'uploaded_docs' not in st.session_state:
    st.session_state.uploaded_docs = list(st.session_state.document_store.keys())

if 'text_store' not in st.session_state:
    st.session_state.text_store = {
        k: st.session_state.document_store[k]['text']
        for k in st.session_state.uploaded_docs
        if 'text' in st.session_state.document_store[k]
    }

if 'chat' not in st.session_state:
    st.session_state.chat = []

if 'ingest_running' not in st.session_state:
    st.session_state.ingest_running = False

st.set_page_config(page_title='Modular RAG', layout='wide')
st.title('📚 Modular RAG — Presentable Reports (Styled)')

tabs = st.tabs(['📥 Ingest', '📄 Documents', '💬 Chat'])

# -----------------------------
# Ingest Tab
# -----------------------------
with tabs[0]:
    st.header('Ingest documents')
    with st.form('ingest_form', clear_on_submit=False):
        doc_type = st.selectbox('Document type', DOC_TYPES, index=0, key='ingest_doc_type')
        files = st.file_uploader('Upload files (pdf/txt/docx)', accept_multiple_files=True, type=['pdf','txt','docx'], key='ingest_files')
        url = st.text_input('Or PDF URL', key='ingest_url')
        submit = st.form_submit_button('Ingest', key='ingest_submit')

    if submit and not st.session_state.ingest_running:
        st.session_state.ingest_running = True
        raise RerunException(RerunData())

    if st.session_state.ingest_running:
        try:
            items = []
            if files:
                for f in files:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(f.name)[1]).name
                    with open(tmp, 'wb') as w:
                        w.write(f.read())
                    items.append((f.name, tmp))
            if url.strip():
                tmp = download_pdf(url.strip())
                items.append((url.strip(), tmp))

            if not items:
                st.error('No files/URL provided.')
                st.session_state.ingest_running = False
                raise RerunException(RerunData())

            overall = st.progress(0)
            total = len(items)
            for i, (name, path) in enumerate(items, start=1):
                if name in st.session_state.document_store:
                    st.warning(f'⏭ Skipping {name} — already ingested')
                    overall.progress(int(i/total*100))
                    continue
                st.write(f'➡ Processing **{name}** as _{doc_type}_')
                text = extract_text_from_file(path)
                if not text.strip():
                    st.info('Running OCR…')
                    text = ocr_pdf(path)
                structured = None
                if doc_type == 'Medical':
                    structured = parse_medical_report(text)
                elif doc_type == 'Financial':
                    structured = parse_financial_document(text)
                meta = { 'text': text, 'source': name, 'local_path': path, 'doc_type': doc_type, 'structured': structured, 'ingested': True }
                st.session_state.document_store[name] = meta
                st.session_state.text_store[name] = text
                if name not in st.session_state.uploaded_docs:
                    st.session_state.uploaded_docs.append(name)
                save_document_store(st.session_state.document_store)
                p = st.progress(0)
                ingest_text(text, name, doc_type=doc_type, st_progress=p)
                overall.progress(int(i/total*100))
            st.success('🎉 Ingestion complete!')
        except Exception as e:
            st.error(f'Ingest error: {e}')
            traceback.print_exc()
        st.session_state.ingest_running = False
        raise RerunException(RerunData())

# -----------------------------
# Documents Tab - Presentable summaries
# -----------------------------
with tabs[1]:
    st.header('Documents')
    if not st.session_state.uploaded_docs:
        st.info('No documents found.')
    else:
        filter_type = st.selectbox('Filter by type', ['All Types'] + DOC_TYPES, key='docs_filter_type')
        if filter_type == 'All Types':
            docs_list = st.session_state.uploaded_docs
        else:
            docs_list = [d for d in st.session_state.uploaded_docs if st.session_state.document_store.get(d, {}).get('doc_type') == filter_type]
        selected = st.selectbox('Select document', docs_list if docs_list else ['(none)'], key='docs_select_doc')

        if selected != '(none)':
            meta = st.session_state.document_store[selected]
            txt = meta.get('text','')

            st.subheader('📄 Document Overview')
            st.markdown(f"**Name:** {meta.get('source')}  ")
            st.markdown(f"**Type:** {meta.get('doc_type')}  ")

            # Presentable structured summary
            structured = meta.get('structured')
            if not structured:
                st.info('No structured summary available for this document.')
            else:
                doc_type = meta.get('doc_type','General')

                if doc_type == 'Medical':
                    summary_text, disclaimer, df = make_presentable_medical_summary(structured)
                    st.markdown('### 🧪 Report Summary')
                    if summary_text:
                        st.write(summary_text)
                    if disclaimer:
                        st.warning(disclaimer)

                    st.markdown('### 📊 Lab Values')

                    if not df.empty:
                        # Option: show styled dataframe (Streamlit native)
                        st.markdown('**Live table (interactive)**')
                        try:
                            styler = style_medical_df(df)
                            st.dataframe(styler, use_container_width=True)
                        except Exception:
                            st.dataframe(df, use_container_width=True)

                        # HTML export and download
                        html_table = html_table_from_df(df, title='Lab Values')
                        full_html = f"<html><head><meta charset='utf-8'><title>Report - {selected}</title></head><body><h2>Report: {selected}</h2>" + html_table + '</body></html>'
                        b = full_html.encode('utf-8')
                        st.download_button('⬇️ Download HTML Summary', b, file_name=f'{selected}_summary.html', mime='text/html')

                        # Also provide a pretty HTML preview
                        with st.expander('HTML Preview'):
                            st.markdown(full_html, unsafe_allow_html=True)

                    else:
                        st.info('No lab values extracted.')

                elif doc_type == 'Financial':
                    st.markdown('### 💰 Financial Summary')
                    st.write(structured.get('summary',''))
                    invoices = structured.get('invoices', [])
                    totals = structured.get('totals', [])
                    if invoices:
                        st.markdown('**Invoice numbers:**')
                        st.write(', '.join(invoices))
                    if totals:
                        st.markdown('**Totals detected:**')
                        st.write([t.get('amount') for t in totals if t.get('amount') is not None])

                else:
                    st.markdown('### Summary')
                    st.write(structured.get('summary','No summary available.'))

            # Full text behind an expander
            with st.expander('📘 View Extracted Full Text'):
                st.write(txt if txt else 'No text available.')

            # Delete button
            if st.button('🗑 Delete document', key='docs_delete_btn'):
                st.session_state.document_store.pop(selected, None)
                if selected in st.session_state.uploaded_docs:
                    st.session_state.uploaded_docs.remove(selected)
                st.session_state.text_store.pop(selected, None)
                save_document_store(st.session_state.document_store)
                st.success('Deleted.')
                raise RerunException(RerunData())

# -----------------------------
# Chat Tab
# -----------------------------
with tabs[2]:
    st.header('Chat')
    type_filter = st.selectbox('Filter by type', ['All Types'] + DOC_TYPES, key='chat_filter_type')
    if type_filter == 'All Types':
        query_docs = st.session_state.uploaded_docs
    else:
        query_docs = [d for d in st.session_state.uploaded_docs if st.session_state.document_store[d]['doc_type'] == type_filter]

    scope = st.selectbox('Query scope', ['ALL'] + query_docs, key='chat_query_scope')
    question = st.text_input('Your question', key='chat_question')
    ask = st.button('Ask', key='chat_ask_btn')

    if ask and question.strip():
        try:
            if scope == 'ALL':
                col = get_collection(MASTER_COLLECTION)
            else:
                col = get_collection(per_doc_collection(scope))

            docs = col.similarity_search(question, k=TOP_K)
            context = '\n\n'.join(d.page_content for d in docs)

            selected_type = st.session_state.document_store[scope]['doc_type'] if scope != 'ALL' else (type_filter if type_filter != 'All Types' else 'General')
            extra_instr = TYPE_INSTRUCTIONS.get(selected_type, TYPE_INSTRUCTIONS['General'])

            if scope != 'ALL':
                structured = st.session_state.document_store.get(scope, {}).get('structured')
                if structured and structured.get('summary'):
                    context = structured.get('summary') + '\n\nFull text context:\n' + context

            prompt = f"""Document type: {selected_type}\n\nInstructions: {extra_instr}\n\nContext:\n{context}\n\nQuestion: {question}\n"""

            with st.spinner('Generating answer...'):
                answer = generate_answer(prompt)

            placeholder = st.empty()
            stream_answer_words(answer, placeholder)

            st.session_state.chat.append(('You', question))
            st.session_state.chat.append(('Assistant', answer))

        except Exception as e:
            st.error(f'Query failed: {e}')
            traceback.print_exc()

    st.subheader('Chat history')
    for role, msg in reversed(st.session_state.chat[-40:]):
        st.markdown(f"**{role}:** {msg}")

