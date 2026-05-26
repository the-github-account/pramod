import ta


def add_technical_indicators(df):
    df["SMA_50"] = ta.trend.sma_indicator(df["Close"], window=50)
    df["SMA_200"] = ta.trend.sma_indicator(df["Close"], window=200)
    df["RSI"] = ta.momentum.rsi(df["Close"], window=14)

    return df


def bullish_trend(df):
    latest = df.iloc[-1]

    return (
        latest["Close"] > latest["SMA_200"]
        and latest["SMA_50"] > latest["SMA_200"]
        and latest["RSI"] > 50
    )
