# llm.py - simple wrapper expecting langchain_ollama OllamaLLM to be available
try:
    from langchain_ollama import OllamaLLM
except Exception:
    OllamaLLM = None

MODEL = 'llama3.1'

def generate_answer(prompt: str) -> str:
    if OllamaLLM is None:
        return '(LLM unavailable)'
    try:
        llm = OllamaLLM(model=MODEL)
        return llm.invoke(prompt)
    except Exception as e:
        return f'(LLM error: {e})'
