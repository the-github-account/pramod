# llm.py
import time
from langchain_ollama import OllamaLLM
from config import LLM_MODEL, STREAM_WORD_DELAY

def generate_answer(prompt: str) -> str:
    try:
        llm = OllamaLLM(model=LLM_MODEL)
        # invoke returns the raw text response
        return llm.invoke(prompt)
    except Exception as e:
        # include exception message to help debugging
        return f"LLM error: {e}"

def stream_answer_words(full_text: str, placeholder, delay: float = STREAM_WORD_DELAY) -> str:
    words = full_text.split()
    built = []
    for w in words:
        built.append(w)
        placeholder.markdown(" ".join(built) + "▌")
        time.sleep(delay)
    placeholder.markdown(" ".join(built))
    return " ".join(built)
