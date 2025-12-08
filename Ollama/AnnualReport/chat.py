import streamlit as st
from query import rag_answer

st.set_page_config(page_title="Lab Report Chatbot", layout="wide")

st.title("🧪 Lab Report Chat Assistant")
st.write("Ask anything about your uploaded lab reports!")

# Store chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input
user_input = st.chat_input("Ask a question about your lab reports...")

if user_input:
    # Add user message
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    # RAG response
    answer = rag_answer(user_input)

    # Add assistant message
    st.session_state.messages.append({"role": "assistant", "content": answer})
    with st.chat_message("assistant"):
        st.markdown(answer)

