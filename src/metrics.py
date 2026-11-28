"""绩效指标：累计收益、年化收益、最大回撤、夏普等。"""

import numpy as np
import pandas as pd

import config

TRADING_DAYS = 252


def drawdown_series(equity):
    peak = equity.cummax()
    return equity / peak - 1


def summarize(equity, rf=None, label=""):
    """输入净值序列，输出常用指标。"""
    rf = config.RISK_FREE if rf is None else rf
    equity = equity.dropna()
    if len(equity) < 2:
        return {}

    daily = equity.pct_change().dropna()
    active = daily[daily.abs() > 0.0001]
    total_return = equity.iloc[-1] / equity.iloc[0] - 1
    years = len(daily) / TRADING_DAYS
    annual_return = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if years > 0 else 0.0
    volatility = daily.std(ddof=1) * np.sqrt(TRADING_DAYS)
    sharpe = (annual_return - rf) / volatility if volatility > 0 else 0.0
    drawdown = drawdown_series(equity)
    max_drawdown = drawdown.min()
    calmar = annual_return / abs(max_drawdown) if max_drawdown < 0 else 0.0

    return {
        "label": label,
        "start": equity.index[0].strftime("%Y-%m-%d"),
        "end": equity.index[-1].strftime("%Y-%m-%d"),
        "days": int(len(daily)),
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "volatility": float(volatility),
        "max_drawdown": float(max_drawdown),
        "sharpe": float(sharpe),
        "calmar": float(calmar),
        "win_rate": float((active > 0).mean()) if len(active) else float((daily > 0).mean()),
        "best_day": float(daily.max()),
        "worst_day": float(daily.min()),
    }


def segment(equity, start, end, rf=None, label=""):
    part = equity[(equity.index >= pd.Timestamp(start)) & (equity.index <= pd.Timestamp(end))]
    if len(part) < 2:
        return {}
    return summarize(part, rf=rf, label=label)


def annual_returns(equity):
    """按自然年统计收益，首年按区间起点计算。"""
    equity = equity.dropna()
    rows = []
    for year, part in equity.groupby(equity.index.year):
        base = part.iloc[0]
        prev = equity[equity.index < part.index[0]]
        if len(prev) > 0:
            base = prev.iloc[-1]
        rows.append({"year": int(year), "return": float(part.iloc[-1] / base - 1)})
    return rows


def excess(strategy_metrics, benchmark_metrics):
    return {
        "annual": strategy_metrics["annual_return"] - benchmark_metrics["annual_return"],
        "total": strategy_metrics["total_return"] - benchmark_metrics["total_return"],
        "drawdown_diff": strategy_metrics["max_drawdown"] - benchmark_metrics["max_drawdown"],
        "sharpe_diff": strategy_metrics["sharpe"] - benchmark_metrics["sharpe"],
    }


def pct(value, digits=2):
    return ("%." + str(digits) + "f%%") % (value * 100)
