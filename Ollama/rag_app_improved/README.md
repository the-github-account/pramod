# Modular RAG App — Advanced

This project contains a Streamlit-based RAG application with:

- Ingest (file upload + URL + OCR)
- Documents viewer with styled medical tables and HTML export
- Chat RAG with streaming responses
- Acronym expansion and explanations (LLM-backed)

Run:

```
pip install -r requirements.txt
streamlit run app.py
```

Note: This environment may require installing system packages (poppler, tesseract) for OCR and Ollama/local LLM setup for full features.
