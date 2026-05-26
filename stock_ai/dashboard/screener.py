import streamlit as st


def render_screener(df):
    st.title("Stock Screener")

    st.dataframe(df)
