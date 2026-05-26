import vectorbt as vbt


def run_backtest(price_series):
    fast_ma = vbt.MA.run(price_series, 50)
    slow_ma = vbt.MA.run(price_series, 200)

    entries = fast_ma.ma_crossed_above(slow_ma)
    exits = fast_ma.ma_crossed_below(slow_ma)

    pf = vbt.Portfolio.from_signals(
        price_series,
        entries,
        exits,
        init_cash=100000,
    )

    return pf
