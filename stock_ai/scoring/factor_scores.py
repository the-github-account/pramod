def calculate_score(row):
    score = 0

    if row["roe"] > 0.20:
        score += 20

    if row["revenue_growth"] > 0.15:
        score += 20

    if row["debt_equity"] < 30:
        score += 15

    if row["profit_margin"] > 0.10:
        score += 15

    pe = row.get("pe")

    if pe and pe < 40:
        score += 10

    return score
