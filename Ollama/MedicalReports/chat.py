import streamlit as st
from query import rag_answer

st.set_page_config(page_title="Lab Report Chatbot", layout="wide")

st.title("🧪 Lab Report Chat Assistant")
st.write("Ask anything about your uploaded lab reports!")

if "chat" not in st.session_state:
    st.session_state.chat = []

user_input = st.text_input("Your Question:", "", key="input")

if st.button("Ask"):
    if user_input:
        st.session_state.chat.append(("You", user_input))
        answer = rag_answer(user_input)
        st.session_state.chat.append(("Assistant", answer))

for sender, msg in st.session_state.chat:
    if sender == "You":
        st.markdown(f"**🧑 You:** {msg}")
    else:
        st.markdown(f"**🤖 Assistant:** {msg}")

