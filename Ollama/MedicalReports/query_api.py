# query_api.py
from fastapi import FastAPI
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
import chromadb
import requests
import json

OLLAMA_URL = "http://localhost:11434"
MODEL = "llama3"   # change to your ollama model name
TOP_K = 5

embedder = SentenceTransformer("all-MiniLM-L6-v2")

# Load Chroma DB
client = chromadb.PersistentClient(path="chroma_db")
collection = client.get_collection("medical_reports")

app = FastAPI()


class QueryReq(BaseModel):
    question: str
    top_k: int = TOP_K


@app.post("/query")
def query(req: QueryReq):
    question = req.question

    # 1. Embed query
    q_emb = embedder.encode(question).tolist()

    # 2. Retrieve context
    results = collection.query(
        query_embeddings=[q_emb],
        n_results=req.top_k,
        include=["documents", "metadatas"]
    )

    docs = results["documents"][0]
    metas = results["metadatas"][0]

    # 3. Build RAG prompt
    context_blocks = []
    for d, m in zip(docs, metas):
        context_blocks.append(f"[{m['source']} page {m['page']}] {d}")

    context = "\n\n---\n\n".join(context_blocks)

    prompt = f"""
You are a careful medical assistant.
Answer ONLY using the extracted medical report text.
If unsure, say you are unsure.

CONTEXT:
{context}

QUESTION: {question}

ANSWER:
"""

    # 4. Call Ollama (streaming)
    resp = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={"model": MODEL, "prompt": prompt},
        stream=True
    )

    full_text = ""

    for line in resp.iter_lines():
        if not line:
            continue
        try:
            obj = json.loads(line.decode("utf-8"))
        except:
            continue

        if "response" in obj:
            full_text += obj["response"]
        if obj.get("done"):
            break

    return {
        "answer": full_text.strip(),
        "sources": metas
    }

