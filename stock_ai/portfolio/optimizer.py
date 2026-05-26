import pandas as pd


def allocate_portfolio(df, capital=1000000):
    top = df.head(10)

    allocation = capital / len(top)

    portfolio = []

    for _, row in top.iterrows():
        portfolio.append(
            {
                "ticker": row["ticker"],
                "allocation": allocation,
                "score": row["score"],
            }
        )

    return pd.DataFrame(portfolio)
