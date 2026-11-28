"""策略信号层：双均线择时、动量与低波打分轮动。"""

import numpy as np
import pandas as pd

import config


def ma_timing(prices, symbol=None, short=None, long=None):
    """沪深300 双均线择时：短均线在长均线上方且收盘价在短均线上方时满仓。"""
    symbol = symbol or config.BENCHMARK
    short = short or config.MA_SHORT
    long = long or config.MA_LONG

    close = prices[symbol]
    ma_short = close.rolling(short).mean()
    ma_long = close.rolling(long).mean()
    signal = ((close > ma_short) & (ma_short > ma_long)).astype(float)
    signal[ma_long.isna()] = 0.0
    # 信号在 T 日收盘生成，回测引擎统一顺延到 T+1 执行
    weights = pd.DataFrame({symbol: signal}, index=prices.index)
    return weights


def _zscore(series):
    std = series.std(ddof=0)
    if std == 0 or pd.isna(std):
        return series * 0.0
    return (series - series.mean()) / std


def _cap_weights(raw, max_weight):
    """按波动率倒数分配后，单只上限约束并重新归一。"""
    weights = raw / raw.sum()
    for _ in range(5):
        clipped = weights.clip(upper=max_weight)
        if clipped.sum() <= 0:
            break
        weights = clipped / clipped.sum()
    return weights


def momentum_rotation(prices, mom_short=None, mom_long=None, vol_window=None,
                      rebalance_days=None, top_k=None, max_weight=None, regime_ma=None):
    """宽基指数轮动：动量强、波动低的指数优先，弱势时空仓。"""
    mom_short = mom_short or config.MOM_SHORT
    mom_long = mom_long or config.MOM_LONG
    vol_window = vol_window or config.VOL_WINDOW
    rebalance_days = rebalance_days or config.REBALANCE_DAYS
    top_k = top_k or config.TOP_K
    max_weight = max_weight or config.MAX_WEIGHT
    regime_ma = regime_ma or config.REGIME_MA

    close = prices
    mom_s = close / close.shift(mom_short) - 1
    mom_l = close / close.shift(mom_long) - 1
    vol = close.pct_change().rolling(vol_window).std() * np.sqrt(252)
    ma_long = close.rolling(60).mean()
    bench_ma = close[config.BENCHMARK].rolling(regime_ma).mean()

    eligible = (close > ma_long) & (mom_s > 0) & mom_s.notna() & vol.notna()

    dates = prices.index
    rows = []
    for pos in range(60, len(dates), rebalance_days):
        date = dates[pos]
        names = [s for s in close.columns if bool(eligible.loc[date, s])]
        weights = {s: 0.0 for s in close.columns}
        # 大盘跌破长期均线时整体空仓，避免在系统性下跌中反复进场
        if close.at[date, config.BENCHMARK] < bench_ma.loc[date]:
            names = []
        if names:
            score = (0.5 * _zscore(mom_s.loc[date, names])
                     + 0.5 * _zscore(mom_l.loc[date, names])
                     - 0.5 * _zscore(vol.loc[date, names]))
            picked = score.sort_values(ascending=False).head(top_k).index.tolist()
            alloc = _cap_weights(1.0 / vol.loc[date, picked], max_weight)
            for name, weight in alloc.items():
                weights[name] = float(weight)
        rows.append(pd.Series(weights, name=date))

    targets = pd.DataFrame(rows)
    targets.index = pd.DatetimeIndex([r.name for r in rows])
    return targets


def rotation_snapshot(prices, date, mom_short=None, mom_long=None, vol_window=None):
    """给出指定日期的因子明细，用于策略页面展示。"""
    mom_short = mom_short or config.MOM_SHORT
    mom_long = mom_long or config.MOM_LONG
    vol_window = vol_window or config.VOL_WINDOW

    close = prices
    mom_s = close / close.shift(mom_short) - 1
    mom_l = close / close.shift(mom_long) - 1
    vol = close.pct_change().rolling(vol_window).std() * np.sqrt(252)
    ma_long = close.rolling(60).mean()

    rows = []
    for symbol in close.columns:
        rows.append(
            {
                "symbol": symbol,
                "name": config.UNIVERSE.get(symbol, symbol),
                "close": round(float(close.loc[date, symbol]), 2),
                "mom_short": round(float(mom_s.loc[date, symbol]) * 100, 2),
                "mom60": round(float(mom_l.loc[date, symbol]) * 100, 2),
                "vol": round(float(vol.loc[date, symbol]) * 100, 2),
                "above_ma60": bool(close.loc[date, symbol] > ma_long.loc[date, symbol]),
                "window": mom_short,
            }
        )
    return rows
