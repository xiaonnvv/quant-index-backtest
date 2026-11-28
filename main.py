"""命令行入口：跑回测，在终端输出指标表，图表与结果文件写入 output 目录。"""

import argparse
import unicodedata

import config
from src import service


def _width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in str(text))


def _pad(text, width, align="left"):
    text = str(text)
    gap = " " * max(width - _width(text), 0)
    return gap + text if align == "right" else text + gap


def _table(headers, rows, aligns):
    widths = [max([_width(headers[i])] + [_width(row[i]) for row in rows])
              for i in range(len(headers))]
    print("  ".join(_pad(headers[i], widths[i], aligns[i]) for i in range(len(headers))))
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        print("  ".join(_pad(row[i], widths[i], aligns[i]) for i in range(len(headers))).rstrip())


def _section(title):
    print()
    print(title)
    print("-" * _width(title))


def _pct(value, digits=2):
    return ("%." + str(digits) + "f%%") % (value * 100)


def _num(value, digits=2):
    return ("%." + str(digits) + "f") % value


def _print_head(payload):
    span = payload["range"]
    params = payload["params"]
    print("宽基指数量化回测系统（命令行版）")
    print("=" * _width("宽基指数量化回测系统（命令行版）"))
    print("数据来源：四只宽基指数日线，akshare 新浪源，本地缓存 data/cache")
    print("回测区间：%s 至 %s，共 %d 个交易日" % (span["start"], span["end"], span["days"]))
    print("样本划分：样本内 %s 至 %s，样本外 %s 至 %s"
          % (span["start"], span["in_sample_end"], span["out_start"], span["end"]))
    print("策略参数：择时 MA%d / MA%d；轮动 %d 日动量、60 日动量、20 日波动率，每 5 日调仓取前 2"
          % (params["ma_short"], params["ma_long"], params["mom_window"]))
    print("基准：沪深300 买入持有，不计费用")
    print("费用设置：择时单边 0.03%，轮动双边 0.05%，空仓资金按 1.5% 年化计息")


def _print_coverage(payload):
    _section("数据覆盖")
    rows = []
    for item in payload["data_summary"]:
        rows.append([item["name"], item["symbol"], item["first"], item["last"], str(item["rows"])])
    _table(["指数", "代码", "起始日", "结束日", "交易日"], rows,
           ["left", "left", "left", "left", "right"])


def _print_full(payload):
    _section("一、全区间绩效")
    rows = []
    for key in ["benchmark", "timing", "rotation"]:
        item = payload["metrics"][key]
        rows.append([item["label"], _pct(item["total_return"]), _pct(item["annual_return"]),
                     _pct(item["volatility"]), _pct(item["max_drawdown"]), _num(item["sharpe"]),
                     _num(item["calmar"]), _pct(item["win_rate"], 1)])
    _table(["策略", "累计收益", "年化收益", "年化波动", "最大回撤", "夏普比率", "Calmar", "日胜率"],
           rows, ["left", "right", "right", "right", "right", "right", "right", "right"])
    print("日胜率剔除空仓计息日，只统计有持仓的交易日。")


def _print_segments(payload):
    _section("二、样本内外对比")
    rows = []
    for seg_key, seg_name in [("in", "样本内"), ("out", "样本外")]:
        for key in ["benchmark", "timing", "rotation"]:
            item = payload["segments"][seg_key][key]
            rows.append([seg_name, item["label"], _pct(item["total_return"]),
                         _pct(item["annual_return"]), _pct(item["max_drawdown"]), _num(item["sharpe"])])
    _table(["区间", "策略", "累计收益", "年化收益", "最大回撤", "夏普比率"],
           rows, ["left", "left", "right", "right", "right", "right"])


def _print_excess(payload):
    _section("三、相对基准的超额")
    rows = []
    for key in ["timing", "rotation"]:
        item = payload["excess"][key]
        rows.append([payload["metrics"][key]["label"], _pct(item["total"]), _pct(item["annual"]),
                     _pct(item["drawdown_diff"]), _num(item["sharpe_diff"])])
    _table(["策略", "累计超额", "年化超额", "回撤差", "夏普差"], rows,
           ["left", "right", "right", "right", "right"])
    print("回撤差为策略最大回撤减基准最大回撤，正数表示回撤比基准更浅。")


def _print_annual(payload):
    _section("四、年度收益")
    labels = ["沪深300基准", "双均线择时", "动量低波轮动"]
    years = sorted({row["year"] for rows in payload["annual"].values() for row in rows})
    lookup = {label: {row["year"]: row["return"] for row in payload["annual"][label]}
              for label in labels}
    rows = []
    for year in years:
        name = str(year) + ("*" if year == years[-1] else "")
        rows.append([name] + [_pct(lookup[label].get(year, 0.0)) for label in labels])
    _table(["年份"] + labels, rows, ["left", "right", "right", "right"])
    print("带 * 的年份为年初至今，不是完整年度。")


def _print_latest(payload):
    latest = payload["latest"]
    params = payload["params"]
    _section("五、最新信号（%s）" % latest["date"])
    rows = []
    for item in latest["snapshot"]:
        rows.append([item["name"], _num(item["close"]), _pct(item["mom_short"] / 100),
                     _pct(item["mom60"] / 100), _pct(item["vol"] / 100),
                     "是" if item["above_ma60"] else "否"])
    _table(["指数", "收盘", "%d 日动量" % params["mom_window"], "60 日动量", "年化波动", "60 日均线上方"],
           rows, ["left", "right", "right", "right", "right", "left"])

    state = "上方" if latest["bench_above"] else "下方"
    print("沪深300 收盘价位于 120 日均线%s（%s 收盘信号）。" % (state, latest["signal_date"]))
    if latest["holdings"]:
        text = "、".join("%s %.1f%%" % (item["name"], item["weight"]) for item in latest["holdings"])
        print("轮动策略目标持仓：%s，其余为现金。" % text)
    else:
        print("轮动策略目标持仓：空仓，组合持有现金等待信号。")


def _print_trading(payload):
    _section("六、交易与持仓")
    rows = []
    for key in ["timing", "rotation"]:
        rows.append([payload["metrics"][key]["label"], str(payload["trade_count"][key]),
                     _num(payload["turnover"][key], 1), _pct(payload["cash_ratio"][key] / 100, 1)])
    _table(["策略", "调仓动作", "累计换手（倍）", "空仓占比"], rows,
           ["left", "right", "right", "right"])
    print("调仓动作为按指数记录的买卖次数，累计换手为逐次换手率之和。")


def _print_scan(payload):
    scan = payload.get("scan")
    if not scan:
        return
    _section("七、参数敏感性")
    rows = []
    for item in scan["ma"]:
        rows.append([str(item["short"]), str(item["long"]), _num(item["sharpe"]),
                     _pct(item["annual"] / 100), _pct(item["maxdd"] / 100)])
    _table(["短均线", "长均线", "夏普比率", "年化收益", "最大回撤"], rows,
           ["right", "right", "right", "right", "right"])

    rows = []
    for item in scan["mom"]:
        rows.append([str(item["window"]), _num(item["sharpe"]),
                     _pct(item["annual"] / 100), _pct(item["maxdd"] / 100)])
    print()
    _table(["动量窗口", "夏普比率", "年化收益", "最大回撤"], rows,
           ["right", "right", "right", "right"])


def _print_files(payload):
    _section("输出文件")
    charts = payload["charts"]
    notes = {
        "equity": "归一化净值曲线，虚线右侧为样本外，三角为择时买卖点",
        "drawdown": "回撤曲线",
        "annual": "年度收益对比",
        "holdings": "轮动策略季度平均仓位",
        "scan": "参数敏感性（均线夏普热力图与动量窗口）",
    }
    rows = [[charts[key], notes[key]] for key in ["equity", "drawdown", "annual", "holdings"]
            if key in charts]
    if "scan" in charts:
        rows.append([charts["scan"], notes["scan"]])
    rows.append([config.METRICS_FILE, "完整结果数据"])
    _table(["文件", "说明"], rows, ["left", "left"])


def main():
    parser = argparse.ArgumentParser(description="宽基指数量化回测系统：双均线择时与动量低波轮动")
    parser.add_argument("--refresh", action="store_true", help="强制重新拉取行情数据")
    parser.add_argument("--ma-short", type=int, default=config.MA_SHORT, help="择时短均线")
    parser.add_argument("--ma-long", type=int, default=config.MA_LONG, help="择时长均线")
    parser.add_argument("--mom-short", type=int, default=config.MOM_SHORT, help="轮动短动量窗口")
    parser.add_argument("--scan", action="store_true", help="附带参数敏感性扫描")
    args = parser.parse_args()

    if args.ma_short < 2 or args.ma_long <= args.ma_short:
        parser.error("均线参数不合法，需要短均线不小于 2 且长均线大于短均线")
    if args.mom_short < 2:
        parser.error("动量窗口不合法，至少为 2")

    params = {"ma_short": args.ma_short, "ma_long": args.ma_long, "mom_window": args.mom_short}
    payload = service.build(params=params, refresh=args.refresh, with_scan=args.scan)

    _print_head(payload)
    _print_coverage(payload)
    _print_full(payload)
    _print_segments(payload)
    _print_excess(payload)
    _print_annual(payload)
    _print_latest(payload)
    _print_trading(payload)
    if args.scan:
        _print_scan(payload)
    _print_files(payload)
    print()
    print("回测完成，结果已写入 %s" % config.METRICS_FILE)


if __name__ == "__main__":
    main()
