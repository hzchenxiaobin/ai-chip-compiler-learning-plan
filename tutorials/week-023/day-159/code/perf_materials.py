#!/usr/bin/env python3
"""第 159 天：整理性能材料——数据汇总＋图表引用＋结论摘要。

核心数字一律从上游 json 现场提取（数字的出生证明＝源文件），口径与数据并列。
"""
from __future__ import annotations
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
OUT = os.path.join(HERE, "outputs")

SOURCES = [
    ("基线", "tutorials/week-022/day-148/code/outputs/baseline.json"),
    ("拆解", "tutorials/week-022/day-149/code/outputs/breakdown.json"),
    ("Roofline", "tutorials/week-022/day-150/code/outputs/roofline.json"),
    ("优化", "tutorials/week-022/day-151/code/outputs/optimize.json"),
    ("分布", "tutorials/week-022/day-152/code/outputs/cross-shape.json"),
    ("反例", "tutorials/week-022/day-153/code/outputs/counterexample.json"),
]

CHARTS = [
    ("基线卡（D148 图 1）", "tutorials/week-022/day-148/images/01-baseline.svg",
     "选型表＋基线卡：160³ 21.95ms/0.373GF＋五要素"),
    ("加速分布（D152 图 1）", "tutorials/week-022/day-152/images/01-distribution.svg",
     "7 shape 加速表：2.5~17.8×＋中位 9.4×"),
    ("反例三候选（D153 图 1）", "tutorials/week-022/day-153/images/01-three-ces.svg",
     "CE1 复测悬置／CE2 对账否决／CE3 tile 反例"),
]


def load_sources():
    data = {}
    for name, rel in SOURCES:
        p = os.path.join(ROOT, rel)
        data[name] = json.load(open(p)) if os.path.exists(p) else None
    return data


def cubic(shape):
    parts = shape.split("x")
    return f"{parts[0]}³" if len(parts) == 3 and parts[0] == parts[1] == parts[2] else shape


def row(name, rel, data):
    """每个数字旁边写「怎么测的」：核心数字与口径同行。"""
    if data is None:
        return {"name": name, "path": rel, "核心数字": "—（源缺失）", "口径": "—"}
    keys = list(data.keys())[:6] if isinstance(data, dict) else f"list[{len(data)}]"
    if name == "基线":
        num = (f"{cubic(data['shape'])} 中位 {data['median_ms']}ms/"
               f"{data['gflops']:.3f}GF")
        cal = (f"llc -O0＋{data['rounds']}×{data['inner_calls']} 中位·"
               f"{data['env']['machine']}（五要素与复现命令见源文件）")
    elif name == "拆解":
        first = data["t_compile_ms"] / (data["t_compile_ms"] + data["t_exec_ms"]) * 100
        num = (f"首次 {first:.1f}% 编译（{data['t_compile_ms']:.0f}ms）／"
               f"稳态 {data['exec_pct']:.0f}% 执行（{data['t_exec_ms']}ms）")
        cal = "首次（含编译）vs 稳态（摊销后）两视角——归因看稳态（D149）"
    elif name == "Roofline":
        num = (f"AI {data['ai_worst']}/{data['ai_cached']}（最坏/cache）｜"
               f"离计算屋顶 {data['dist_to_compute']}×／访存 {data['dist_to_mem_worst']}×")
        peak = data["measured_gflops"] * data["dist_to_compute"]
        cal = (f"实测 {data['measured_gflops']}GF（D148 冻结）·"
               f"屋顶＝教学估算（隐含峰值≈{peak:.0f}GF，拐点 {data['knee']}）")
    elif name == "优化":
        b, a, t, c = data["baseline"], data["expA_O2"], data["expB_tile"], data["expC_combo"]
        tile = t["best_tile"].replace(" ", "")
        num = (f"O2 {a['speedup']}×（H1 ✓）／tile{tile} {t['speedup']}×（H2 ✗）／"
               f"组合 {c['speedup']}×（当日基线 {b['ms']}ms）")
        r, ic = data["meta"]["rounds"]["baseline_expA"], data["meta"]["inner_calls"]["baseline_expA"]
        cal = f"分母＝当日基线 {b['ms']}ms（{r}×{ic} 口径·与 D148 不同天不同轮）"
    elif name == "分布":
        sp = sorted(r_["speedup"] for r_ in data)
        worst = min(data, key=lambda r_: r_["speedup"])
        best = max(data, key=lambda r_: r_["speedup"])
        ok = all(r_["correct"] for r_ in data)
        num = (f"{len(data)} shape {sp[0]}~{sp[-1]}×（中位 {statistics.median(sp)}×·"
               f"最差 {worst['shape']} {worst['speedup']}×·最好 {best['shape']} {best['speedup']}×）")
        cal = f"O0/O2 同日同 shape 对照·{len(data)} 行全{'✓' if ok else '✗'}（allclose 正确性门）"
    else:  # 反例
        ratios = [r_["ratio"] for r_ in data["ce1"]]
        faster = all(r_ < 1 for r_ in ratios)
        num = (f"ce1 复测 O2 {'全更快' if faster else '非全更快'}（{min(ratios)}~{max(ratios)}×）"
               "＋ce2/ce3 对账引用")
        cal = "ctypes 逐次调用计时（µs 级·FFI 开销主导）——反例区带环境＋口径戳（D153）"
    return {"name": name, "path": rel, "keys": keys, "核心数字": num, "口径": cal}


def conclusion(d):
    bl, bd, rf, op, cs, ce = (d[k] for k, _ in SOURCES)
    if bl and rf:
        peak = rf["measured_gflops"] * rf["dist_to_compute"]
        s1 = (f"{cubic(bl['shape'])} 朴素 O0 基线 {bl['median_ms']}ms/{bl['gflops']:.3f}GF"
              f"（离计算屋顶 {rf['dist_to_compute']}×——屋顶≈{peak:.0f}GF 为 D150 教学口径）")
    else:
        s1 = "基线（源缺失）"
    s2 = (f"稳态执行占 {bd['exec_pct']:.0f}%（D149 拆解——嫌疑唯一）" if bd
          else "拆解（源缺失）")
    if rf:
        s3 = (f"Roofline 两屋顶都远（{rf['dist_to_compute']}×/{rf['dist_to_mem_worst']}×——"
              "执行效率瓶颈）")
    else:
        s3 = "Roofline（源缺失）"
    if op:
        tile = op["expB_tile"]["best_tile"].replace(" ", "")
        s4 = (f"O2 {op['expA_O2']['speedup']}×（H1 ✓）／"
              f"tile{tile} {op['expB_tile']['speedup']}×（H2 ✗）"
              f"——D151 当日基线 {op['baseline']['ms']}ms")
    else:
        s4 = "优化（源缺失）"
    if cs:
        sp = sorted(r_["speedup"] for r_ in cs)
        s5 = f"跨 {len(cs)} shape {sp[0]}~{sp[-1]}×（中位 {statistics.median(sp)}×）"
    else:
        s5 = "分布（源缺失）"
    s6 = "反例是「环境＋口径」的函数（本机复测 O2 更快——不复现先查口径）"
    return "；".join([s1, s2, s3, s4, s5, s6]) + "。"


def main():
    os.makedirs(OUT, exist_ok=True)
    data = load_sources()
    # 口径声明前置：读者先看口径再看数字（信任的顺序）
    summary = {
        "标题": "minic 性能材料汇总",
        "口径声明": {
            "基线五要素": "shape 160³／朴素 O0／7×3 中位／arm64 Darwin（clang 23.1.5）／复现命令——缺一即轶事（D148）",
            "统计": "中位数抗离群＋P90 尾部＋两层统计（D138 口径）",
            "环境戳": "版本/平台＋计时口径随数字同行——跨环境/跨口径复用反例与复用优化同样危险（D153 教训）",
        },
        "数据源": [row(name, rel, data[name]) for name, rel in SOURCES],
        "图表引用": [
            {"name": n, "path": p, "要点": k} for n, p, k in CHARTS
        ],
        "结论": conclusion(data),
    }
    n_ok = sum(1 for name, _ in SOURCES if data[name] is not None)
    ok = n_ok >= 5
    summary["判定"] = {
        "在位": f"{n_ok}/6",
        "判定线": "≥5/6 在位 → PASS（允许一源缺失）",
        "结果": "PASS" if ok else "FAIL",
    }
    json.dump(summary, open(os.path.join(OUT, "perf-summary.json"), "w"),
              ensure_ascii=False, indent=2)
    print(f"数据源：{n_ok}/6 在位")
    print("判定线：≥5/6 在位 → PASS（允许一源缺失——缺谁看本行）")
    print(f"结论：{summary['结论'][:60]}...")
    print(f"判定：{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
