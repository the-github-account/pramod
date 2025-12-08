# ingest.py
import os
import chromadb
from utils_pdf import extract_pdf_text,  embed_texts, chunk_text

REPORT_DIR = "pdfs"
DB_DIR = "db/chroma"

# NEW Chroma API (v0.5+)
client = chromadb.PersistentClient(path=DB_DIR)

collection = client.get_or_create_collection(
    name="lab_reports",
    metadata={"hnsw:space": "cosine"}
)

def ingest_reports():
    files = [f for f in os.listdir(REPORT_DIR) if f.endswith(".pdf")]
    print("Found PDFs:", files)

    for pdf in files:
        path = os.path.join(REPORT_DIR, pdf)
        print(f"Processing: {pdf}")

        text = extract_pdf_text(path)
        chunks = chunk_text(text)

        embeddings = embed_texts(chunks).tolist()

        ids = [f"{pdf}_{i}" for i in range(len(chunks))]
        metas = [{"file": pdf, "chunk": i} for i in range(len(chunks))]

        collection.add(
            ids=ids,
            documents=chunks,
            metadatas=metas,
            embeddings=embeddings
        )

        print(f"✓ Ingested {len(chunks)} chunks.")

    print("Done! Database saved.")

if __name__ == "__main__":
    ingest_reports()
