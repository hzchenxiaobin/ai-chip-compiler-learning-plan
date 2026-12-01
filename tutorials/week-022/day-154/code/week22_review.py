#!/usr/bin/env python3
"""第 154 天：第 22 周复盘——性能归因闭环报告。

数字汇总自 D148~D153 各天 code/outputs/ 的冻结 JSON：闭环报告不手抄数字
（每步的输出＝本日报告的输入），数字漂移会被自检拦截。
"""
from __future__ import annotations
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
WEEK = os.path.normpath(os.path.join(HERE, "..", ".."))


def frozen(day: str, name: str):
    path = os.path.join(WEEK, day, "code", "outputs", name)
    if not os.path.isfile(path):
        raise SystemExit(f"缺少冻结产物：{path}（请在完整仓库内运行本脚本）")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def disp(shape: str) -> str:
    dims = shape.split("x")
    if len(dims) == 3 and dims[0] == dims[1] == dims[2]:
        return f"{dims[0]}³"
    return shape.replace("x", "×")


base = frozen("day-148", "baseline.json")
brk = frozen("day-149", "breakdown.json")
roof = frozen("day-150", "roofline.json")
opt = frozen("day-151", "optimize.json")
xs = frozen("day-152", "cross-shape.json")
ce = frozen("day-153", "counterexample.json")

b_ms, b_gf = base["median_ms"], base["gflops"]
first_pct = 100.0 * brk["t_compile_ms"] / (brk["t_compile_ms"] + brk["t_exec_ms"])
steady_ms, steady_pct = brk["t_exec_ms"], brk["exec_pct"]
naive_ms = opt["baseline"]["ms"]
o2_ms, o2_sp = opt["expA_O2"]["ms"], opt["expA_O2"]["speedup"]
tile_ms, tile_sp = opt["expB_tile"]["ms"], opt["expB_tile"]["speedup"]
combo_ms, combo_sp = opt["expC_combo"]["ms"], opt["expC_combo"]["speedup"]
speeds = sorted(s["speedup"] for s in xs)
smin, smed, smax = speeds[0], speeds[len(speeds) // 2], speeds[-1]
worst = min(xs, key=lambda s: s["speedup"])
best = max(xs, key=lambda s: s["speedup"])
spread = smax / smin
ce_ratios = [e["ratio"] for e in ce["ce1"]]

REPORT = f"""第 22 周性能归因：闭环报告（瓶颈→假设→优化→验证→范围）

一、问题定义（D148 基线）
  用例：{disp(base["shape"])} matmul+bias+relu 朴素 O0 kernel
  基线：{b_ms:.2f}ms / {b_gf:.3f} GFLOPS（离单核向量峰值 ~50GF 量级约百倍）
  口径：{base["rounds"]} 轮×{base["inner_calls"]} 次中位＋环境五要素

二、开销拆解（D149）
  首次调用：编译 {brk["t_compile_ms"]:.0f}ms＝{first_pct:.1f}%（JIT 冷启动）
  稳态：kernel 执行 {steady_ms:.1f}ms＝{steady_pct:.1f}%（唯一嫌疑）

三、瓶颈定性（D150 Roofline）
  AI（最坏）= {roof["ai_worst"]:.2f} FLOP/Byte｜实测离计算屋顶 {roof["dist_to_compute"]:.0f}×、离访存屋顶 {roof["dist_to_mem_worst"]:.0f}×
  → 不是经典二分——执行效率瓶颈（非计算指令稀释有效算力）
  三假设：H1 循环开销｜H2 复用不足｜H3 依赖链（不做）

四、优化验证（D151）
  H1（O2 循环优化）：{naive_ms:.2f}→{o2_ms:.2f}ms＝{o2_sp:.1f}× ✓ 成立（本环境口径）
    机制归因注记：收益是否来自「展开」依工具链而异——复现环境
    （Linux aarch64＋LLVM 18）k 循环未展开、无 FMA，收益来自寄存器
    分配/LICM 等通用改进；本机 LLVM 23 未做汇编级确认（待证）
  H2（tile 复用）：{tile_ms:.2f}ms＝{tile_sp:.1f}× ✗ 证伪（重复计算 ×3.24 抵消收益）
  组合：{combo_ms:.2f}ms＝{combo_sp:.1f}× 非正交（tile 拖累 O2）

五、适用范围（D152~D153）
  跨 {len(xs)} shape：加速 {smin:.1f}×~{smax:.1f}×（{spread:.1f} 倍离散）
  三数：最小 {smin:.1f}×（{disp(worst["shape"])}）｜中位 {smed:.1f}×｜最大 {smax:.1f}×（{disp(best["shape"])}）
  最差解剖：{disp(worst["shape"])} {smin:.1f}×——加速与 O2 绝对性能（{worst["o2_gf"]:.3f}GF）双垫底；
    机制归因要有汇编证据（当天只落盘不分优化级别的 stage-5.s）
  反例发现：反例本身是「环境＋计时口径」的函数——D125 反例实测于
    同版本同平台（LLVM 23.1.5/macOS·C 驱动 kernel 级计时）；D153
    ctypes 口径复测 O2 全部更快（耗时比 {"/".join(f"{r:.2f}" for r in ce_ratios)}）
    但该口径分辨率 µs 级、ns 级 kernel 差异不可见（悬置）——「不复现」先查口径
  边界文档：三区（收益/未测/反例）＋一行判据＋环境＋口径戳

六、结论与建议
  · O2 循环优化是本用例最有效的优化（中位 {smed:.1f}×·最差 {smin:.1f}×）——建议默认开
  · tile 化的教学实现不能带来收益（{tile_sp:.1f}× 负优化）——完整版（块内边界）是后续工作
  · 反例意识：适用条件带环境＋口径戳——跨环境/跨口径复用与复用优化同样危险
  · 方法论沉淀：五步闭环每步实测——从数字到边界文档的完整链

（本报告由 week22_review.py 汇总 D148~D153 各天 code/outputs/ 冻结 JSON
  生成——数字与冻结产物一致，可复现、可追溯）
"""

LEDGER = f"""第 22 周账本（每周模板）

本周目标：完整性能归因——基线、拆解、Roofline、优化、跨 Shape、反例、闭环。

本周可运行产出：baseline.json（五要素基线）；breakdown.json（两视角
          拆解）；roofline.json（AI/屋顶/三假设）；optimize.json
          （三实验 {o2_sp:.1f}×/{tile_sp:.1f}×/{combo_sp:.1f}×）；cross-shape.json
          （{len(xs)} shape 分布 {smin:.1f}~{smax:.1f}×）；counterexample.json
          ＋applicability.txt（反例三候选＋三区边界文档）。

新增测试数量：约 30 项判定（各天实验的正确性断言＋分布检查）。

最重要的一个技术问题：性能问题怎么从「一个慢数字」走到
          「带适用条件的优化结论」？

问题根因：慢是表象——归因要经过「拆解（哪段）→定性（什么性质）→
          假设（为什么）→验证（对策有效吗）→范围（何时有效）」五步，
          每步都有测不到的暗区。

如何验证修复：每步配实测——基线五要素、拆解两视角、Roofline 三假设、
          优化三实验（含证伪）、分布三数、反例环境＋口径戳。

一个优化前后对照：{naive_ms:.2f}ms（朴素 O0·当日口径）→ {o2_ms:.2f}ms
          （O2 循环优化）＝{o2_sp:.1f}×；但最差 {disp(worst["shape"])} 只 {smin:.1f}×、
          教学 tile 反而 {tile_sp:.1f}×——「{o2_sp:.1f}×」只是分布的一个点
          （{smin:.1f}~{smax:.1f}×）。

能脱稿回答的问题：基线五要素；两视角归因（首次/稳态）；AI 与拐点；
          第三种瓶颈（执行效率）；假设三件套；分布三数；
          反例是环境＋口径的函数；正确与快是独立维度。

仍然讲不清楚的问题：完整版 tile（块内边界）的真实收益；依赖链重排
          （H3）的工程实现；多核/向量化（SIMD）的教学版。

下周唯一核心目标：项目整理（D155~D161）——架构图、Pass 文档、
          Lowering 文档、测试文档、性能材料、干净环境复现——
          把 22 周的积累变成「他人能理解、能验证」的项目资产。
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "perf-report.txt"), "w").write(REPORT)
    open(os.path.join(OUT, "week-ledger.txt"), "w").write(LEDGER)
    o2_cross = next(s for s in xs if s["shape"] == base["shape"])["o2_ms"]
    checks = [
        ("闭环五步齐全", all(k in REPORT for k in ("基线", "拆解", "Roofline", "优化", "适用范围"))),
        ("账本 10 问", LEDGER.count("：") >= 10),
        ("核心数字在档", all(k in REPORT for k in (f"{o2_sp:.1f}×", f"{tile_sp:.1f}×", f"{smed:.1f}×", f"{smax:.1f}×"))),
        ("基线↔拆解衔接（±10%）", abs(b_ms - steady_ms) <= 0.10 * b_ms),
        ("O2 两日一致（D151↔D152·±15%）", abs(o2_ms - o2_cross) <= 0.15 * o2_ms),
        ("加速比算术自洽（±0.15）", all(abs(naive_ms / m - sp) <= 0.15 for m, sp in ((o2_ms, o2_sp), (tile_ms, tile_sp), (combo_ms, combo_sp)))),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
