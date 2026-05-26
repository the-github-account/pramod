from scoring.factor_scores import calculate_score


def rank_stocks(df):
    df["score"] = df.apply(calculate_score, axis=1)
    return df.sort_values("score", ascending=False)
