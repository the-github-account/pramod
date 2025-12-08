# utils_pdf.py
import fitz

def extract_pdf_text(path):
    doc = fitz.open(path)
    text = ""
    for i, page in enumerate(doc):
        page_text = page.get_text("text")
        text += f"\n\n--- PAGE {i+1} ---\n" + page_text
    return text


def chunk_text(text, chunk_size=1500, overlap=200):
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start = end - overlap
    return chunks

from sentence_transformers import SentenceTransformer

embedder = SentenceTransformer("all-MiniLM-L6-v2")

def embed_texts(texts):
    return embedder.encode(texts, convert_to_numpy=True)

