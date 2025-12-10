import streamlit as st
from store import load_document_store, save_document_store
from ingestion import extract_text_from_file, ocr_pdf
from medical_parser import parse_medical_report
from explanations import get_acronym_info
import pandas as pd

st.title("RAG App Minimal")

if "docs" not in st.session_state:
    st.session_state.docs=load_document_store()

uploaded=st.file_uploader("Upload",accept_multiple_files=True)
if uploaded:
    for f in uploaded:
        text=f.read().decode("latin1","ignore")
        st.session_state.docs[f.name]={"text":text,"structured":parse_medical_report(text)}
    save_document_store(st.session_state.docs)

doc=st.selectbox("Select doc", list(st.session_state.docs.keys()))
if doc:
    d=st.session_state.docs[doc]
    st.write("### Summary")
    st.write(d["structured"]["summary"])
    df=pd.DataFrame(d["structured"]["tests"])
    st.write(df)
