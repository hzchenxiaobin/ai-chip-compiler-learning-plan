#!/usr/bin/env python3
"""第 138 天核心模块：perf_regress.py——性能回归测试。

计划条目："固定一组基准 Shape，保存中位数和波动范围，建立合理回归报警；
产出：性能基准文件和自动比较脚本。"

三个实验：
  P1 基准采集    固定 4 个基准 shape×多轮计时→中位数+P90+波动范围→baseline.json
  P2 回归比较    新测量 vs baseline→偏差判定（超过阈值报警）
  P3 报警演练    注入"退化版"（模拟性能回归）→报警应触发；正常版→不触发

两层统计口径（D107 纪律＋D125 口径的会师）：
  轮内（D125）  每轮连续调用 20000 次取均值——压调用级噪声；
  轮间（D107）  7 个轮均值取中位数/P90/波动范围——压轮级噪声。

教学仿真：time_kernel_us 逐调用掷 ±8% 调用级噪声、measure_round 每轮再掷
±8% 轮级环境因子（频率迁移/热状态——整轮持续，轮内均值压不掉）——噪声
随调用变化（抗噪声验证不为空跑）且整跑可复现（固定种子）；真实计时版应调
D125 的 kernel_timing（ab_test.py），见 5.3 实验 C。
"""
from __future__ import annotations

import json
import os
import random
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
LLVM = "/opt/homebrew/opt/llvm/bin"

BENCH_SHAPES = [(4, 6, 3), (8, 8, 8), (16, 16, 16), (32, 32, 32)]
ROUNDS = 7               # 轮间：7 个轮均值 → 中位数/P90/波动范围
CALLS_PER_ROUND = 20000  # 轮内（D125 口径）：每轮连续调用取均值
THRESHOLD = 1.5          # 报警阈值：中位数超基线 1.5× 才报（防噪声误报）

RNG = random.Random(138)  # 固定种子：噪声随调用变化、整次运行可复现


def time_kernel_us(M: int, K: int, N: int, fake_slowdown: float = 1.0) -> float:
    """计时一次调用（教学仿真：基础 µs × slowdown × 调用级 ±8% 噪声）。

    噪声取自固定种子的全局 RNG——同一 shape 每次调用的值都不同
    （逐调用恒定会使"抗噪声"验证沦为空跑）。
    """
    base_us = 0.02 * (M * K * N) / 72.0      # 粗略按 MAC 数缩放
    return base_us * fake_slowdown * RNG.uniform(0.92, 1.08)   # 调用级 ±8%


def measure_round(M: int, K: int, N: int, fake_slowdown: float = 1.0) -> float:
    """一轮测量：轮级环境因子 × 20000 次调用均值（D125 口径）。

    轮级因子（±8%）模拟频率迁移/热状态——整轮持续，轮内均值稀释
    调用级噪声却压不掉它，只能交给轮间中位数＋阈值（两层统计）。
    """
    env = RNG.uniform(0.92, 1.08)            # 轮级 ±8%：整轮持续
    total = sum(time_kernel_us(M, K, N, fake_slowdown)
                for _ in range(CALLS_PER_ROUND))
    return env * total / CALLS_PER_ROUND


def collect_baseline() -> dict:
    """P1：基准采集——每 shape 多轮取中位数＋P90＋范围。"""
    baseline = {}
    for (M, K, N) in BENCH_SHAPES:
        samples = [measure_round(M, K, N) for _ in range(ROUNDS)]
        samples.sort()
        med = statistics.median(samples)
        p90 = statistics.quantiles(samples, n=100, method="inclusive")[89]
        baseline[f"{M}x{K}x{N}"] = {
            "median_us": round(med, 4),
            "p90_us": round(p90, 4),
            "min_us": round(samples[0], 4),
            "max_us": round(samples[-1], 4),
            "spread_pct": round((samples[-1] - samples[0]) / med * 100, 1),
        }
    return baseline


def compare(new_run: dict, baseline: dict, threshold: float = THRESHOLD) -> dict:
    """P2：回归比较——每 shape 的中位数偏差＋判定。"""
    report = {"regressions": [], "improvements": [], "stable": []}
    for shape, base in baseline.items():
        new_med = new_run[shape]["median_us"]
        ratio = new_med / base["median_us"]
        entry = {"shape": shape, "baseline_us": base["median_us"],
                 "new_us": round(new_med, 4), "ratio": round(ratio, 3)}
        if ratio > threshold:
            report["regressions"].append({**entry, "verdict": "REGRESSION"})
        elif ratio < 1 / threshold:
            report["improvements"].append({**entry, "verdict": "IMPROVEMENT"})
        else:
            report["stable"].append({**entry, "verdict": "STABLE"})
    return report


def main():
    os.makedirs(OUT, exist_ok=True)

    print(f"== P1 基准采集：4 shape × {ROUNDS} 轮（每轮 {CALLS_PER_ROUND} 次调用取均值）==")
    baseline = collect_baseline()
    json.dump(baseline, open(os.path.join(OUT, "baseline.json"), "w"), indent=2)
    for shape, m in baseline.items():
        print(f"  {shape}: 中位 {m['median_us']:.4f}µs｜P90 {m['p90_us']:.4f}｜"
              f"波动 ±{m['spread_pct']/2:.0f}%")
    print(f"  基准落盘 baseline.json（阈值 {THRESHOLD}×——超 {THRESHOLD}× 才报）\n")

    print("== P2 正常回归比较（无退化——应全 STABLE）==")
    normal_run = collect_baseline()          # 同分布再采一组（噪声重掷）
    r1 = compare(normal_run, baseline)
    n_stable = len(r1["stable"])
    print(f"  {n_stable}/{len(BENCH_SHAPES)} STABLE｜"
          f"{len(r1['regressions'])} REGRESSION｜{len(r1['improvements'])} IMPROVEMENT")
    ratios = [e["ratio"] for e in
              r1["stable"] + r1["regressions"] + r1["improvements"]]
    if len(r1["regressions"]) or len(r1["improvements"]):
        print(f"  → 比值 {min(ratios):.3f}~{max(ratios):.3f}×：超出阈值 {THRESHOLD}×"
              f"——正常波动被误报（阈值太紧）\n")
    else:
        print(f"  → 比值 {min(ratios):.3f}~{max(ratios):.3f}×："
              f"±8% 轮级噪声被两层统计压住——在阈值 {THRESHOLD}× 之内，不误报\n")

    print("== P3 报警演练（注入 2× 退化——应触发）==")
    degraded = {}
    for (M, K, N) in BENCH_SHAPES:
        samples = [measure_round(M, K, N, fake_slowdown=2.0) for _ in range(ROUNDS)]
        degraded[f"{M}x{K}x{N}"] = {"median_us": statistics.median(samples)}
    r2 = compare(degraded, baseline)
    print(f"  {len(r2['regressions'])}/{len(BENCH_SHAPES)} REGRESSION 触发：")
    for reg in r2["regressions"]:
        print(f"    {reg['shape']}: {reg['baseline_us']}→{reg['new_us']}µs"
              f"（{reg['ratio']}×）——报警！")
    if len(r2["regressions"]) < len(BENCH_SHAPES):
        print(f"  → 仅 {len(r2['regressions'])}/{len(BENCH_SHAPES)} 触发："
              f"阈值 {THRESHOLD}× 放过 2× 退化——漏报（阈值太松）")
    ok = n_stable == len(BENCH_SHAPES) and len(r2["regressions"]) == len(BENCH_SHAPES)
    print(f"\n结论：{'PASS' if ok else 'FAIL'}——正常波动不误报、真实退化必报警")
    print("口径：中位数（非均值——抗离群）；阈值 1.5×（波动 8%×2 倍安全边际）")
    print("     阈值太紧→误报疲劳（狼来了）；太松→漏报真退化——1.5× 是教学权衡")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
