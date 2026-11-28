"""流程编排：串起数据、信号、回测、指标与图表，并缓存结果。"""

import json
import os
from datetime import datetime

import pandas as pd

import config
from src import backtest, data_feed, metrics, plotting, signals

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_FILE = os.path.join(BASE_DIR, config.METRICS_FILE)
CHART_DIR = os.path.join(BASE_DIR, config.CHART_DIR)

LABELS = {"benchmark": "沪深300基准", "timing": "双均线择时", "rotation": "动量低波轮动"}


def _normalize(series):
    return series / series.iloc[0]


def compute(params=None, refresh=False):
    """按参数跑一遍完整回测，返回内存中的结果对象。"""
    params = params or {}
    ma_short = int(params.get("ma_short", config.MA_SHORT))
    ma_long = int(params.get("ma_long", config.MA_LONG))
    mom_window = int(params.get("mom_window", config.MOM_SHORT))

    prices, summary = data_feed.load_prices(list(config.UNIVERSE.keys()), refresh=refresh)

    benchmark_equity = _normalize(backtest.buy_hold(prices))
    timing_result = backtest.run_backtest(
        prices,
        signals.ma_timing(prices, short=ma_short, long=ma_long),
        cost_rate=config.COST_TIMING,
    )
    rotation_result = backtest.run_backtest(
        prices,
        signals.momentum_rotation(prices, mom_short=mom_window),
        cost_rate=config.COST_ROTATION,
    )

    equities = {
        "沪深300基准": benchmark_equity,
        "双均线择时": timing_result["equity"],
        "动量低波轮动": rotation_result["equity"],
    }

    return {
        "params": {"ma_short": ma_short, "ma_long": ma_long, "mom_window": mom_window},
        "prices": prices,
        "summary": summary,
        "equities": equities,
        "timing": timing_result,
        "rotation": rotation_result,
        "benchmark": benchmark_equity,
    }


def _pack(result):
    """把内存结果整理成可直接写入 json、供命令行打印的结构。"""
    equities = result["equities"]
    split_date = config.IN_SAMPLE_END
    index = equities["沪深300基准"].index
    out_dates = index[index > pd.Timestamp(split_date)]
    out_start = out_dates[0].strftime("%Y-%m-%d") if len(out_dates) else split_date
    end_date = index[-1].strftime("%Y-%m-%d")

    pairs = [("benchmark", equities["沪深300基准"]),
             ("timing", equities["双均线择时"]),
             ("rotation", equities["动量低波轮动"])]

    metrics_all = {key: metrics.summarize(series, label=LABELS[key]) for key, series in pairs}

    segments = {
        "in": {key: metrics.segment(series, equities["沪深300基准"].index[0], split_date,
                                    label=LABELS[key]) for key, series in pairs},
        "out": {key: metrics.segment(series, out_start, end_date,
                                     label=LABELS[key]) for key, series in pairs},
    }

    annual = {label: metrics.annual_returns(series) for label, series in equities.items()}

    timing = result["timing"]
    rotation = result["rotation"]
    timing_trades = timing["trades"].to_dict("records") if len(timing["trades"]) else []
    rotation_trades = rotation["trades"].to_dict("records") if len(rotation["trades"]) else []

    timing_cash = float(1 - timing["weights"].sum(axis=1).mean())
    rotation_cash = float(1 - rotation["weights"].sum(axis=1).mean())

    latest_date = equities["沪深300基准"].index[-1]
    bench_close = result["prices"][config.BENCHMARK]
    bench_ma = bench_close.rolling(config.REGIME_MA).mean()
    bench_above = bool(bench_close.loc[latest_date] > bench_ma.loc[latest_date])
    latest_weights = rotation["weights"].iloc[-1]
    latest_holdings = []
    for symbol, weight in latest_weights.items():
        if weight > 0.001:
            latest_holdings.append(
                {
                    "symbol": symbol,
                    "name": config.UNIVERSE.get(symbol, symbol),
                    "weight": round(float(weight) * 100, 1),
                }
            )

    latest_signal_date = rotation["weights"].index[-1]
    snapshot = signals.rotation_snapshot(result["prices"], latest_signal_date)

    payload = {
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "range": {
            "start": equities["沪深300基准"].index[0].strftime("%Y-%m-%d"),
            "end": end_date,
            "in_sample_end": split_date,
            "out_start": out_start,
            "days": int(len(equities["沪深300基准"])),
        },
        "params": result["params"],
        "metrics": metrics_all,
        "segments": segments,
        "annual": annual,
        "excess": {
            "timing": metrics.excess(metrics_all["timing"], metrics_all["benchmark"]),
            "rotation": metrics.excess(metrics_all["rotation"], metrics_all["benchmark"]),
        },
        "trade_count": {
            "timing": len(timing_trades),
            "rotation": len(rotation_trades),
        },
        "turnover": {
            "timing": round(float(timing["turnover"]), 1),
            "rotation": round(float(rotation["turnover"]), 1),
        },
        "cash_ratio": {
            "timing": round(timing_cash * 100, 1),
            "rotation": round(rotation_cash * 100, 1),
        },
        "latest": {
            "date": latest_date.strftime("%Y-%m-%d"),
            "signal_date": latest_signal_date.strftime("%Y-%m-%d"),
            "holdings": latest_holdings,
            "snapshot": snapshot,
            "bench_above": bench_above,
        },
        "data_summary": result["summary"],
    }

    for item in [payload["metrics"], payload["segments"]]:
        for key in item.values():
            for field in ["total_return", "annual_return", "volatility", "max_drawdown",
                          "sharpe", "calmar", "win_rate", "best_day", "worst_day"]:
                if field in key:
                    key[field] = round(float(key[field]), 6)

    return payload


def _charts(result):
    """画出净值、回撤、年度收益与持仓，返回相对路径。"""
    equities = result["equities"]
    normalized = pd.DataFrame({label: _normalize(series) for label, series in equities.items()})
    drawdowns = pd.DataFrame({label: metrics.drawdown_series(series) for label, series in equities.items()})
    trades = result["timing"]["trades"].to_dict("records") if len(result["timing"]["trades"]) else []
    annual = {label: metrics.annual_returns(series) for label, series in equities.items()}

    plotting.plot_equity(normalized, config.IN_SAMPLE_END, trades,
                         os.path.join(CHART_DIR, "equity.png"))
    plotting.plot_drawdown(drawdowns, os.path.join(CHART_DIR, "drawdown.png"))
    plotting.plot_annual(annual, os.path.join(CHART_DIR, "annual.png"))
    plotting.plot_holdings(result["rotation"]["weights"], os.path.join(CHART_DIR, "holdings.png"))

    return {
        "equity": config.CHART_DIR + "/equity.png",
        "drawdown": config.CHART_DIR + "/drawdown.png",
        "annual": config.CHART_DIR + "/annual.png",
        "holdings": config.CHART_DIR + "/holdings.png",
    }


def scan(result):
    """参数网格粗扫：均线组合与动量窗口的夏普、年化、回撤。"""
    prices = result["prices"]
    ma_rows = []
    for short in [5, 10, 20, 30]:
        for long in [40, 60, 90, 120]:
            if long <= short + 5:
                continue
            run = backtest.run_backtest(prices, signals.ma_timing(prices, short=short, long=long),
                                        cost_rate=config.COST_TIMING)
            stats = metrics.summarize(run["equity"])
            sharpe = stats["sharpe"]
            ma_rows.append({
                "short": short,
                "long": long,
                "sharpe": 0.0 if abs(sharpe) < 0.005 else round(sharpe, 3),
                "annual": round(stats["annual_return"] * 100, 2),
                "maxdd": round(stats["max_drawdown"] * 100, 2),
            })

    mom_rows = []
    for window in [10, 20, 40, 60]:
        run = backtest.run_backtest(prices, signals.momentum_rotation(prices, mom_short=window),
                                    cost_rate=config.COST_ROTATION)
        stats = metrics.summarize(run["equity"])
        mom_rows.append({
            "window": window,
            "sharpe": round(stats["sharpe"], 3),
            "annual": round(stats["annual_return"] * 100, 2),
            "maxdd": round(stats["max_drawdown"] * 100, 2),
        })

    plotting.plot_scan(ma_rows, mom_rows, os.path.join(CHART_DIR, "scan.png"))
    return {"ma": ma_rows, "mom": mom_rows}


def build(params=None, refresh=False, with_scan=False):
    """完整构建：回测、出图、写 metrics.json，返回结果字典。"""
    result = compute(params=params, refresh=refresh)
    payload = _pack(result)
    payload["charts"] = _charts(result)
    if with_scan:
        payload["scan"] = scan(result)
        payload["charts"]["scan"] = config.CHART_DIR + "/scan.png"

    os.makedirs(os.path.dirname(RESULTS_FILE), exist_ok=True)
    with open(RESULTS_FILE, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return payload
