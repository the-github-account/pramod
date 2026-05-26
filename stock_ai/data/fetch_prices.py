import yfinance as yf
import pandas as pd
from data.universe import NIFTY_50


def fetch_price_data(period="1y"):
    all_data = {}

    for symbol in NIFTY_50:
        try:
            df = yf.download(symbol, period=period)
            df["Ticker"] = symbol
            all_data[symbol] = df
            print(f"Fetched {symbol}")
        except Exception as e:
            print(symbol, e)

    return all_data
