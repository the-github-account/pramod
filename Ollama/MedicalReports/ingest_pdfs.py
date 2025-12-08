# ingest_pdfs.py
import os
import uuid
import pdfplumber
import pytesseract
from PIL import Image
from sentence_transformers import SentenceTransformer
import chromadb

# CONFIG
PDF_DIR = "pdfs"
CHROMA_DIR = "chroma_db"
EMBED_MODEL_NAME = "all-MiniLM-L6-v2"  # CPU-friendly
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 300

# Initialize embedding model
embedder = SentenceTransformer(EMBED_MODEL_NAME)

# Initialize Chroma Persistent Client (NEW API)
client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_or_create_collection(
    name="medical_reports",
    metadata={"hnsw:space": "cosine"}  # recommended
)


def extract_text_from_pdf(path):
    texts = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()

            if text and text.strip():
                texts.append((i + 1, text))
            else:
                # Fallback OCR
                img = page.to_image(resolution=200).original
                ocr_text = pytesseract.image_to_string(img)
                texts.append((i + 1, ocr_text))

    return texts


def chunk_text(text):
    text = text.strip()
    if len(text) <= CHUNK_SIZE:
        return [text]

    chunks = []
    start = 0
    L = len(text)

    while start < L:
        end = start + CHUNK_SIZE
        chunk = text[start:end]

        # Try to break at sentence boundary
        last_period = chunk.rfind(". ")
        if last_period > CHUNK_SIZE * 0.5:
            chunk = chunk[: last_period + 1]
            end = start + len(chunk)

        chunks.append(chunk.strip())
        start = end - CHUNK_OVERLAP

    return chunks


def ingest_all():
    for fname in os.listdir(PDF_DIR):
        if not fname.lower().endswith(".pdf"):
            continue

        path = os.path.join(PDF_DIR, fname)
        print(f"\n📄 Ingesting: {fname}")

        pages = extract_text_from_pdf(path)

        docs, metadatas, ids = [], [], []

        for page_num, text in pages:
            page_chunks = chunk_text(text)
            for idx, chunk in enumerate(page_chunks):
                uid = str(uuid.uuid4())
                docs.append(chunk)
                metadatas.append({
                    "source": fname,
                    "page": page_num,
                    "chunk": idx
                })
                ids.append(uid)

        if not docs:
            continue

        print(f" → Embedding {len(docs)} chunks...")
        embeddings = embedder.encode(docs, convert_to_numpy=True)

        collection.add(
            documents=docs,
            embeddings=embeddings.tolist(),
            metadatas=metadatas,
            ids=ids
        )

        print(f" ✔ Completed ingestion of {fname}. {len(docs)} chunks stored.")

    print("\n🎉 Ingestion Finished.")


if __name__ == "__main__":
    ingest_all()

