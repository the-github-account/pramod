# config.py
CHROMA_DIR = "chroma_db"
DOC_STORE_PATH = "document_store.json"
MASTER_COLLECTION = "rag_master"

EMBED_MODEL = "mxbai-embed-large"
LLM_MODEL = "llama3.1"  # set to your preferred Ollama model

CHUNK_SIZE = 700
CHUNK_OVERLAP = 150
TOP_K = 4

STREAM_WORD_DELAY = 0.02  # seconds per word for streaming simulation

# supported doc types
DOC_TYPES = ["General", "Medical", "Financial", "Legal", "Technical"]

# type-specific instruction snippets
TYPE_INSTRUCTIONS = {
    "General": "Answer based only on the provided context.",
    "Medical": (
        "You are a clinical assistant. Extract lab/test values and compare with reference ranges if present. "
        "Explain results in plain language and include a safety disclaimer: do not provide medical advice; encourage consultation with a licensed clinician."
    ),
    "Financial": (
        "You are a financial analyst. Extract numeric totals, transactions, balances, and summarize financial health. "
        "Report detected invoices, totals, and anomalies."
    ),
    "Legal": (
        "You are a legal summarizer. Extract parties, key clauses, obligations and deadlines. "
        "Do not provide legal advice; present findings neutrally."
    ),
    "Technical": (
        "You are a technical writer. Explain acronyms, summarize architecture/steps, and produce an actionable summary for engineers."
    ),
}
