def detect_risks(row):
    risks = []

    if row["debt_equity"] > 100:
        risks.append("High debt")

    if row["profit_margin"] < 0:
        risks.append("Negative margins")

    return risks
