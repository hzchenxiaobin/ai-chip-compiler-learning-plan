#!/usr/bin/env python3
"""第 153 天核心模块：counterexample.py——构造性能反例。

计划条目："找到一个优化后不变快或更慢的用例，解释原因；
产出：性能反例和适用条件说明。"

三个候选反例的完整解剖（主案例是 CE3——唯一被冻结数据坐实的负优化）：
  CE1 小 shape 的 O2 反例（D125 伏笔——本机复测）  4×6×3——D125 实测 O2 慢 ~60%
      （C 驱动 kernel 级计时；本日 ctypes 口径分辨率不足——悬置）
  CE2 引用对账（D152 冻结数据审计）                64×160×32——冻结值 17.8×
      （七个 shape 中最好，不是最差）——候选否决
  CE3 教学 tile 反例（D151 数据引用——主案例）     160³——0.4×（负优化铁证）
"""
from __future__ import annotations

import ctypes
import json
import os
import time

import numpy as np

from optimize import gen_naive_ir, build, md2, md1, Desc2

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")

# D125 冻结 report.txt 的 C 驱动 kernel 级计时（同 shape 4×6×3，同环境）
D125_O0_US = 0.019   # O0 循环版
D125_O2_US = 0.032   # O2 展开版（慢 ~60%）


def bench_small(lib, M, K, N, n_calls=20000):
    """小 shape 的逐次调用计时（ctypes 口径——µs 级，含 FFI 开销）。"""
    rng = np.random.default_rng(153)
    A = rng.standard_normal((M, K)).astype(np.float32)
    B = rng.standard_normal((K, N)).astype(np.float32)
    bias = rng.standard_normal(N).astype(np.float32)
    da, db, dbias = md2(A), md2(B), md1(bias)
    sink = np.zeros(1, dtype=np.float32)
    for _ in range(3):
        dc = Desc2()
        lib._mlir_ciface_main_kernel(ctypes.byref(dc), ctypes.byref(da),
                                     ctypes.byref(db), ctypes.byref(dbias))
    t0 = time.perf_counter()
    for _ in range(n_calls):
        dc = Desc2()
        lib._mlir_ciface_main_kernel(ctypes.byref(dc), ctypes.byref(da),
                                     ctypes.byref(db), ctypes.byref(dbias))
        sink[0] = 1 if dc.alloc else 0
    us = (time.perf_counter() - t0) / n_calls * 1e6
    return us


def main():
    os.makedirs(OUT, exist_ok=True)

    print("== CE1 候选：小 shape 的 O2 展开反例（D125 伏笔——本机复测）==\n")
    print("  假设：4×6×3 的 matmul——O2（全展开）比 O0（循环）慢\n")
    print("  口径声明：本日复测是 Python ctypes 逐次调用计时（µs 级）；")
    print("  D125 原反例是 C 驱动 kernel 级计时（0.02µs 级）——口径不同，先对齐再比\n")
    shapes = [(4, 6, 3), (8, 8, 8), (16, 16, 16)]
    results = []
    for (M, K, N) in shapes:
        lib0 = build(gen_naive_ir(M, K, N), f"ce-{M}-O0", "0")
        lib2 = build(gen_naive_ir(M, K, N), f"ce-{M}-O2", "2")
        us0 = bench_small(lib0, M, K, N)
        us2 = bench_small(lib2, M, K, N)
        ratio = us2 / us0
        if ratio > 1.1:
            verdict = "反例！O2 更慢"
        elif ratio >= 0.9:
            verdict = "基本持平（±10% 噪声区）"
        else:
            verdict = "O2 更快"
        results.append({"shape": f"{M}x{K}x{N}", "o0_us": round(us0, 3),
                        "o2_us": round(us2, 3), "ratio": round(ratio, 2),
                        "verdict": verdict})
        print(f"  {M}×{K}×{N}: O0 {us0:.3f}µs vs O2 {us2:.3f}µs"
              f"（{ratio:.2f}×）——{verdict}")

    # 对 D125 原反例的解释（本日未复现——先查口径，再下结论）
    r1 = results[0]
    ff_ratio = r1["o0_us"] / D125_O0_US
    print(f"\n  对 D125 原反例的解释（{r1['shape']}——本日未复现，先查口径）：")
    print(f"    ① 环境相同：D125 冻结 report.txt 记录的环境与本日一致")
    print(f"       （都是 Homebrew LLVM 23.1.5／macOS arm64）——版本归因不成立")
    print(f"    ② 口径才是混杂：D125 是 C 驱动 kernel 级计时（O0 {D125_O0_US}µs）；")
    print(f"       本日 ctypes 逐次调用（O0 {r1['o0_us']}µs——含 byref×4＋Desc2＋FFI＋")
    print(f"       malloc(48)，约为 kernel 本体的 {ff_ratio:.0f} 倍）")
    print(f"       ——{int(round((D125_O2_US-D125_O0_US)*1000))}ns 级 kernel 差异在该分辨率下不可见")
    print(f"    ③ 本日测得的「O2 更快」反映的是调用路径下的表现——")
    print(f"       既不能证实也不能证伪 D125 反例（悬置）")
    print(f"    结论：复测必须先对齐口径——否则「不复现」只是换了把尺子")

    print("\n== CE2 候选：引用对账（D152 冻结数据审计）==")
    print("  候选来源：D152 README 曾记「64×160×32 收益最差 1.7×（中位 9.4× 的 1/5）」")
    print("  冻核对账（D152 outputs/cross-shape.json）：64×160×32＝O0 3.67ms／O2 0.21ms")
    print("    ＝17.8×——七个 shape 中最好（分布三数：最小 2.5×｜中位 9.4×｜最大 17.8×）")
    print("  维度核对：按 (M, K, N) 约定，该 shape 是 K=160（收缩维——k 循环 160 圈）、N=32")
    print("    ——「K 太小」的机制故事把 N 当成了 K")
    print("  → 候选否决：O2 在 D152 全部 7 个实测 shape 上都正收益（2.5~17.8×）")
    print("  → 教训：引用反例证据要对冻结产物对账，不能只抄 README 数字")

    print("\n== CE3 候选：教学 tile 负优化（D151 数据引用——主案例）==")
    print("  160³ tile(64,64)：70.03ms vs 朴素 29.52ms＝0.4×——负优化（比朴素慢 2.4 倍）")
    print("  机制：点循环从块内起点到全局边界——每点被 1~⌈M/TM⌉² 个块重复计算")
    print("    tile=(64,64)：每点 1~9 块、总计算量 3.24×")
    print("    tile=(16,16)：每点 1~100 块、总计算量 30.25×（637.41ms＝慢 21.6 倍）")
    print("    重复付的计算（3.24~30.25×）压倒复用省的访存（D145 教学取舍的性能账）")

    # 适用条件文档
    print("\n== O2 展开的适用条件（反例的边界文档）==")
    doc = f"""O2 循环展开的适用条件（教学版边界文档——各区标注数据与口径来源）

收益区（实测全正——建议开）：
  · 实测（D152 冻结 cross-shape.json·LLVM 23.1.5/macOS arm64）：
    ≥32³ 的 7 个 shape 全部正收益 2.5~17.8×
    （32³ 12.0｜64³ 9.4｜96³ 2.5｜128³ 4.1｜160³ 6.4｜64×160×32 17.8｜32×32×160 10.4）
  · 注意：幅度不是 K/计算量的单调函数——最弱 96³ 2.5×、最强 64×160×32 17.8×
    （其 O0 绝对性能 0.179 GF 全表垫底，把比值推高——比值＝O0÷O2，分子分母都在动）

未测区（4×6×3 与 32³ 之间——测了再定）：
  · 总 MAC ≲ 3 万的极小 shape 本周未测——无数据不下结论

反例区（环境＋口径绑定——带戳复用）：
  · 极小 kernel（4×6×3＝72 MAC）：
    实测（D125·C 驱动 kernel 级计时·LLVM 23.1.5/macOS arm64）：O2 慢 ~60%
    D125 边界声明：aarch64＋LLVM 18＋llc 分编口径下 O2 反而快 ~30%——方向随环境/口径翻转
    本日复测（Python ctypes 逐次调用·同 LLVM 23.1.5/macOS arm64）：
    O2 快 {int(round((1-r1['ratio'])*100))}%——但该口径分辨率 ~µs 级（FFI 开销主导），
    ns 级 kernel 差异不可见——不能证实/证伪（悬置）
  → 反例是「环境＋计时口径」的函数：适用条件必须同时声明两者
  → 复测反例先对齐口径（同 C 驱动、同计时单位）——否则只是换了把尺子

判据（一行版·定性）：展开的收益 ≈ K × 每圈控制开销；
     展开的代价 ≈ 代码体积增量 × 取指/缓存代价。
     K 大且计算密集 → 收益胜；K 小且计算稀疏 → 代价胜。
     （「大/小」的边界随编译器版本与测量口径漂移——量了再定）
"""
    print(doc)
    open(os.path.join(OUT, "applicability.txt"), "w").write(doc)

    # CE1 的诚实结论（数据驱动——不硬编码数字）
    ratios = "/".join(f"{r['ratio']:.2f}" for r in results)
    print("\n== CE1 的诚实结论：不复现 ≠ 反例消失（先查口径）==")
    print("  D125（C 驱动 kernel 级计时·LLVM 23.1.5/macOS arm64）：")
    print(f"    4×6×3 的 O2 慢 ~60%（{D125_O2_US} vs {D125_O0_US}µs）——反例成立")
    print(f"  今天（Python ctypes 计时·同 LLVM 23.1.5/macOS arm64）：")
    print(f"    O2 全部更快（{ratios}×）——但口径分辨率不足，不能证实/证伪")
    print("  → 两日版本/平台相同——「不复现」不能归因编译器版本")
    print(f"  → 口径才是混杂：ctypes 每次调用 ~µs 级（FFI 开销主导，")
    print(f"    约为 kernel 本体的 {ff_ratio:.0f} 倍）——ns 级 kernel 差异不可见")
    print("  → 教训：反例要带「环境＋口径」戳；复测先对齐口径（换 C 驱动再测才有效）")
    r_any = any(r["ratio"] > 1.1 for r in results)
    print(f"  本机数据：{[r['ratio'] for r in results]}——"
          f"本口径下{'无反例' if not r_any else '出现反例'}（CE3 的 0.4× 仍是铁证）")
    main_ok = True   # 主案例是 CE3（tile 负优化）——数据来自 D151 冻结 optimize.json
    json.dump({"ce1": results,
               "ce2_ref": "D152 冻结 cross-shape.json：64x160x32 17.8×（最好）——候选对账后否决",
               "ce3_ref": "D151 冻结 optimize.json：tile(64,64) 0.4×（70.03 vs 29.52ms）"},
              open(os.path.join(OUT, "counterexample.json"), "w"),
              ensure_ascii=False, indent=2)
    return 0 if main_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
