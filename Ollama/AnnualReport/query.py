# query.py

import chromadb
import requests
import json
from sentence_transformers import SentenceTransformer

DB_DIR = "chroma_db"
#DB_DIR = "db/chroma"

# --- Chroma v0.5+ Client ---
client = chromadb.PersistentClient(path=DB_DIR)

collection = client.get_or_create_collection(
    name="lab_reports",
    metadata={"hnsw:space": "cosine"}
)

# --- Embedding Model ---
embedder = SentenceTransformer("all-MiniLM-L6-v2")

def embed_texts(texts):
    return embedder.encode(texts, convert_to_numpy=True)

# --- Retrieve Top-K Chunks ---
def retrieve(query, k=4):
    q_emb = embed_texts([query])[0].tolist()
    result = collection.query(
        query_embeddings=[q_emb],
        n_results=k
    )
    return result["documents"][0], result["metadatas"][0]

# --- Build Prompt for LLM ---
def build_prompt(docs, meta, question):
    prompt = "You are an expert medical lab report interpreter. Use ONLY the data provided below.\n\n"

    for i, d in enumerate(docs):
        prompt += f"--- Source {i+1} (file={meta[i]['file']}, chunk={meta[i]['chunk']}) ---\n{d}\n\n"

    prompt += f"User question: {question}\n"
    prompt += "Provide a clear, structured, clinical explanation.\n"

    return prompt

# --- Ollama Streaming-Compatible Caller ---
def ask_ollama(prompt, model="llama3"):
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "temperature": 0,
        "stream": True
    }

    response = requests.post(url, json=payload, stream=True)

    final_text = ""
    for line in response.iter_lines():
        if not line:
            continue
        try:
            obj = json.loads(line.decode("utf-8"))
            final_text += obj.get("response", "")
        except json.JSONDecodeError:
            continue  # ignore malformed lines

    return final_text

# --- End-to-End RAG Answer ---
def rag_answer(question):
    docs, meta = retrieve(question)
    prompt = build_prompt(docs, meta, question)
    return ask_ollama(prompt)

# --- Standalone Test ---
if __name__ == "__main__":
    print(rag_answer("Summarize all abnormal lab values."))

