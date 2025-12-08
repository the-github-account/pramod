# server.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from query import rag_answer

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/ask")
def ask(q: str):
    answer = rag_answer(q)
    return {"question": q, "answer": answer}

