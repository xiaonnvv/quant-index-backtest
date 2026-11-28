"""回测引擎：目标权重驱动、逐日市值演化，计入交易费用与空仓利息。"""

import pandas as pd

import config


def run_backtest(prices, targets, cost_rate=None, cash_rate=None, initial=None):
    """targets 为信号日的目标权重，统一顺延到下一交易日收盘执行。"""
    cost_rate = config.COST_TIMING if cost_rate is None else cost_rate
    cash_rate = config.CASH_RATE if cash_rate is None else cash_rate
    initial = config.INITIAL_CAPITAL if initial is None else initial

    dates = prices.index
    symbols = prices.columns.tolist()
    daily_cash_rate = (1 + cash_rate) ** (1 / 252) - 1

    exec_plan = {}
    for date in targets.index:
        pos = dates.get_loc(date)
        if pos + 1 < len(dates):
            exec_plan[dates[pos + 1]] = targets.loc[date]

    holdings = {symbol: 0.0 for symbol in symbols}
    cash = initial
    equity = []
    weight_rows = []
    trades = []
    total_turnover = 0.0
    prev_date = None

    for date in dates:
        if prev_date is not None:
            for symbol in symbols:
                change = prices.at[date, symbol] / prices.at[prev_date, symbol] - 1
                holdings[symbol] *= 1 + change
            cash *= 1 + daily_cash_rate

        value = cash + sum(holdings.values())
        turnover = 0.0

        if date in exec_plan:
            row = exec_plan[date]
            target_values = {s: value * float(row.get(s, 0.0)) for s in symbols}
            turnover = sum(abs(target_values[s] - holdings[s]) for s in symbols) / value if value > 0 else 0.0
            cost = turnover * cost_rate * value
            for symbol in symbols:
                before = holdings[symbol] / value if value > 0 else 0.0
                after = target_values[symbol] / value if value > 0 else 0.0
                if abs(after - before) > 0.002:
                    trades.append(
                        {
                            "date": date.strftime("%Y-%m-%d"),
                            "symbol": symbol,
                            "name": config.UNIVERSE.get(symbol, symbol),
                            "side": "买入" if after > before else "卖出",
                            "before": round(before, 4),
                            "after": round(after, 4),
                        }
                    )
            holdings = target_values
            cash = value - sum(target_values.values()) - cost
            value = value - cost
            total_turnover += turnover

        equity.append(value)
        weight_rows.append(
            {s: (holdings[s] / value if value > 0 else 0.0) for s in symbols}
        )
        prev_date = date

    equity_series = pd.Series(equity, index=dates, name="equity")
    weights = pd.DataFrame(weight_rows, index=dates)
    trades_df = pd.DataFrame(trades)

    return {
        "equity": equity_series,
        "weights": weights,
        "trades": trades_df,
        "turnover": total_turnover,
    }


def buy_hold(prices, symbol=None):
    """基准：单只指数买入持有，首日归一化为 1.0。"""
    symbol = symbol or config.BENCHMARK
    close = prices[symbol]
    return close / close.iloc[0]
