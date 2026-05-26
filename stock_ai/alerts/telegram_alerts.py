import requests
from config.settings import TELEGRAM_BOT_TOKEN
from config.settings import TELEGRAM_CHAT_ID


def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
    }

    requests.post(url, data=payload)
