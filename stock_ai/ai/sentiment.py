from textblob import TextBlob


def get_sentiment(news_text):
    sentiment = TextBlob(news_text).sentiment.polarity

    if sentiment > 0.2:
        return "Bullish"

    if sentiment < -0.2:
        return "Bearish"

    return "Neutral"
