import pandas as pd


def run_fundamental_screen(df):
    screened = df[
        (df["roe"] > 0.15)
        & (df["debt_equity"] < 50)
        & (df["revenue_growth"] > 0.10)
    ]

    return screened
