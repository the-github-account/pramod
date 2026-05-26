import streamlit as st

from data.fetch_fundamentals import fetch_fundamentals
from screener.fundamental_screener import run_fundamental_screen
from scoring.ranking import rank_stocks
from portfolio.optimizer import allocate_portfolio


st.set_page_config(layout="wide")

st.title("Indian Stock AI Platform")

fundamentals = fetch_fundamentals()

screened = run_fundamental_screen(fundamentals)

ranked = rank_stocks(screened)

portfolio = allocate_portfolio(ranked)

st.header("Top Ranked Stocks")
st.dataframe(ranked)

st.header("Suggested Portfolio")
st.dataframe(portfolio)
