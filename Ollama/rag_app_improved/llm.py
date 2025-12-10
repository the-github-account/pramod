# Dummy LLM for offline usage
def generate_answer(prompt):
    return "LLM response for: " + prompt[:200]
def stream_answer_words(text, placeholder):
    placeholder.write(text)
