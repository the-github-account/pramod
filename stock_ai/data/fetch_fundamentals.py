import yfinance as yf
import pandas as pd
from data.universe import NIFTY_50


def fetch_fundamentals():
    rows = []

    for ticker in NIFTY_50:
        try:
            stock = yf.Ticker(ticker)
            info = stock.info

            rows.append(
                {
                    "ticker": ticker,
                    "market_cap": info.get("marketCap"),
                    "pe": info.get("trailingPE"),
                    "roe": info.get("returnOnEquity"),
                    "debt_equity": info.get("debtToEquity"),
                    "revenue_growth": info.get("revenueGrowth"),
                    "profit_margin": info.get("profitMargins"),
                }
            )

        except Exception as e:
            print(ticker, e)

    return pd.DataFrame(rows)
