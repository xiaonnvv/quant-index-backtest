"""图表层：生成回测结果的 png 图，供报告与命令行输出使用。"""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager, rcParams

import config

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHART_DIR = os.path.join(BASE_DIR, config.CHART_DIR)

COLOR_BENCH = "#8A959E"
COLOR_TIMING = "#16324F"
COLOR_ROTATION = "#B2352B"
COLOR_GRID = "#DCE3EA"
COLOR_TEXT = "#2B3A45"


def setup_style():
    installed = {font.name for font in font_manager.fontManager.ttflist}
    for name in ["Microsoft YaHei", "SimHei", "Noto Sans SC"]:
        if name in installed:
            rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            break
    rcParams["axes.unicode_minus"] = False
    rcParams["axes.edgecolor"] = "#C7D2DB"
    rcParams["axes.labelcolor"] = COLOR_TEXT
    rcParams["xtick.color"] = "#5D6B76"
    rcParams["ytick.color"] = "#5D6B76"
    rcParams["text.color"] = COLOR_TEXT
    rcParams["figure.facecolor"] = "white"
    rcParams["savefig.facecolor"] = "white"


def _finish(fig, path):
    os.makedirs(CHART_DIR, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_equity(norm_df, split_date, trades, path):
    """归一化净值曲线，标出样本分界与择时策略买卖点。"""
    setup_style()
    fig, ax = plt.subplots(figsize=(10.2, 4.6))
    colors = {
        "沪深300基准": COLOR_BENCH,
        "双均线择时": COLOR_TIMING,
        "动量低波轮动": COLOR_ROTATION,
    }
    widths = {"沪深300基准": 1.3, "双均线择时": 1.8, "动量低波轮动": 1.8}
    for column in norm_df.columns:
        ax.plot(norm_df.index, norm_df[column], label=column,
                color=colors.get(column, "#4A5A66"), linewidth=widths.get(column, 1.4))

    split = pd.Timestamp(split_date)
    ax.axvline(split, color="#B9A27A", linestyle="--", linewidth=1)
    ax.text(split, ax.get_ylim()[1] * 0.985, " 样本外", fontsize=9, color="#8A6F42", va="top")

    series = norm_df["双均线择时"]
    for trade in trades:
        date = pd.Timestamp(trade["date"])
        if date in series.index:
            y = series.loc[date]
            if trade["side"] == "买入":
                ax.scatter(date, y, marker="^", s=34, color="#B2352B", zorder=5)
            else:
                ax.scatter(date, y, marker="v", s=34, color="#1E6E55", zorder=5)

    ax.set_ylabel("净值（起点 = 1.0）")
    ax.grid(True, color=COLOR_GRID, linewidth=0.7, alpha=0.9)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=3)
    return _finish(fig, path)


def plot_drawdown(drawdown_df, path):
    setup_style()
    fig, ax = plt.subplots(figsize=(10.2, 3.4))
    colors = {"沪深300基准": COLOR_BENCH, "双均线择时": COLOR_TIMING, "动量低波轮动": COLOR_ROTATION}
    for column in drawdown_df.columns:
        ax.plot(drawdown_df.index, drawdown_df[column] * 100, label=column,
                color=colors.get(column, "#4A5A66"), linewidth=1.4)
    ax.set_ylabel("回撤（%）")
    ax.grid(True, color=COLOR_GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower left", frameon=False, fontsize=9, ncol=3)
    return _finish(fig, path)


def plot_annual(annual_map, path):
    setup_style()
    years = sorted({row["year"] for rows in annual_map.values() for row in rows})
    fig, ax = plt.subplots(figsize=(10.2, 3.6))
    width = 0.26
    colors = {"沪深300基准": COLOR_BENCH, "双均线择时": COLOR_TIMING, "动量低波轮动": COLOR_ROTATION}
    for index, (label, rows) in enumerate(annual_map.items()):
        values = {row["year"]: row["return"] * 100 for row in rows}
        offsets = np.arange(len(years)) + (index - 1) * width
        ax.bar(offsets, [values.get(year, 0) for year in years], width=width,
               label=label, color=colors.get(label, "#4A5A66"))
    ax.set_xticks(np.arange(len(years)))
    ax.set_xticklabels([str(year) + ("*" if year == years[-1] else "") for year in years], fontsize=9)
    ax.axhline(0, color="#8C9AA5", linewidth=0.9)
    values = [row["return"] * 100 for rows in annual_map.values() for row in rows]
    ax.set_ylim(min(values) * 1.12 - 1, max(values) * 1.12 + 1)
    ax.set_ylabel("年度收益（%）")
    ax.grid(True, axis="y", color=COLOR_GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=3)
    return _finish(fig, path)


def plot_holdings(weights, path):
    """轮动策略的季度平均仓位热力图，比逐日堆叠更易读。"""
    setup_style()
    quarterly = weights.resample("QE").mean().fillna(0)
    symbols = list(quarterly.columns)
    cash = (1 - quarterly.sum(axis=1)).clip(lower=0)
    matrix = np.vstack([quarterly[s] * 100 for s in symbols] + [cash * 100])
    labels = [config.UNIVERSE.get(s, s) for s in symbols] + ["现金"]

    fig, ax = plt.subplots(figsize=(10.2, 3.3))
    image = ax.imshow(matrix, aspect="auto", cmap="Blues", vmin=0, vmax=100)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=9)
    ticks = [i for i, date in enumerate(quarterly.index) if date.month == 3]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(quarterly.index[i].year) for i in ticks], fontsize=9)
    ax.set_xlabel("季度平均仓位（深色为高仓位）")
    fig.colorbar(image, ax=ax, shrink=0.85, label="仓位（%）")
    return _finish(fig, path)


def plot_scan(ma_rows, mom_rows, path):
    """参数实验：均线组合夏普热力图 + 动量窗口指标。"""
    setup_style()
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.6), gridspec_kw={"width_ratios": [1.35, 1]})

    frame = pd.DataFrame(ma_rows)
    pivot = frame.pivot(index="long", columns="short", values="sharpe")
    ax = axes[0]
    image = ax.imshow(pivot.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([str(c) for c in pivot.columns], fontsize=9)
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(i) for i in pivot.index], fontsize=9)
    ax.set_xlabel("短均线（日）")
    ax.set_ylabel("长均线（日）")
    ax.set_title("择时参数与夏普比率", fontsize=10)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            value = pivot.values[i, j]
            if not np.isnan(value):
                ax.text(j, i, "%.2f" % value, ha="center", va="center", fontsize=8,
                        color="white" if value > np.nanmean(pivot.values) else "#1F3444")
    fig.colorbar(image, ax=ax, shrink=0.8)

    ax = axes[1]
    windows = [row["window"] for row in mom_rows]
    sharpes = [row["sharpe"] for row in mom_rows]
    ax.bar([str(w) for w in windows], sharpes, color="#2F5F87", width=0.5)
    ax.set_xlabel("动量窗口（日）")
    ax.set_ylabel("夏普比率")
    ax.set_title("轮动动量窗口敏感性", fontsize=10)
    ax.grid(True, axis="y", color=COLOR_GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    return _finish(fig, path)
