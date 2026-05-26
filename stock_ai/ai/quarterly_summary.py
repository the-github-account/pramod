from openai import OpenAI
from config.settings import OPENAI_API_KEY

client = OpenAI(api_key=OPENAI_API_KEY)


def summarize_results(text):
    prompt = f"""
    Summarize the quarterly results.

    Extract:
    - Revenue growth
    - Profit growth
    - Margin trend
    - Management guidance
    - Risks

    Text:
    {text}
    """

    response = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": prompt}],
    )

    return response.choices[0].message.content
