"""数据接入层：从 akshare 拉取宽基指数日线，本地缓存并对齐。"""

import os
import time

import akshare as ak
import pandas as pd

import config

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(BASE_DIR, config.DATA_DIR)


def _cache_file(symbol):
    return os.path.join(CACHE_DIR, "%s.csv" % symbol)


def fetch_index(symbol):
    """拉取单只指数全部日线。新浪源不依赖东方财富，限流风险低。"""
    raw = ak.index_zh_daily_sina(symbol=symbol)
    df = raw[["date", "open", "high", "low", "close", "volume"]].copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date")
    df = df[df["close"] > 0]
    return df.reset_index(drop=True)


def load_index(symbol, refresh=False):
    """优先读本地缓存，缺失或指定刷新时才请求接口。"""
    path = _cache_file(symbol)
    if refresh or not os.path.exists(path):
        os.makedirs(CACHE_DIR, exist_ok=True)
        df = fetch_index(symbol)
        df.to_csv(path, index=False, encoding="utf-8")
        time.sleep(0.6)
    else:
        df = pd.read_csv(path, parse_dates=["date"])
    return df


def load_prices(symbols, start=None, end=None, refresh=False):
    """按基准指数交易日对齐，收盘价缺失只向前填充，不造数据。"""
    start = start or config.START_DATE
    end = end or config.END_DATE

    frames = {}
    summary = []
    for symbol in symbols:
        df = load_index(symbol, refresh=refresh)
        df = df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))]
        frames[symbol] = df.set_index("date")["close"]
        summary.append(
            {
                "symbol": symbol,
                "name": config.UNIVERSE.get(symbol, symbol),
                "first": df["date"].min().strftime("%Y-%m-%d"),
                "last": df["date"].max().strftime("%Y-%m-%d"),
                "rows": len(df),
            }
        )

    benchmark = frames[config.BENCHMARK]
    prices = pd.DataFrame({s: series.reindex(benchmark.index) for s, series in frames.items()})
    prices = prices.ffill()
    prices = prices.dropna(how="any")
    prices.index.name = "date"

    return prices, summary
