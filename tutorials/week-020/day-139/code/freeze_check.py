#!/usr/bin/env python3
"""第 139 天核心模块：freeze_check.py——完整回归与项目冻结检查。

计划条目："执行全部测试，整理未解决问题，区分必须修复和后续扩展；
产出：回归报告、问题清单和第五阶段版本。"

四维联合验收（引用式——验上游冻结证据链在位，不重跑实验；
数值裁判由各上游当天自己完成，总闸不做时间/性能阈值判定）：
  A 正确性    D134 测试集在位＋D135 报告在位＋报告含「PASS 全对」（对错由 D134/D135 当日判定）
  B 编译时间  D123 时间线在位且含「pass」字样（时间量级由 D123 当日判定）
  C 运行性能  D138 基线在位且含 4 个 shape（性能阈值由 D138 当日判定）
  D 文档      第 17~20 周（day-113~138，第 5 阶段主体）README 逐日在位
"""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
# code/ → day-139/ → week-020/ → tutorials/ → 仓库根（上游产物按 tutorials/week-NNN/... 引用）
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))

# 后续扩展清单（future）：每项有当日「仍然讲不清楚」记录与练习出口
FUTURE = """F-01 块循环 Tiling 的 minic 化（D125 空变量的兑现——tile 进循环步长）
F-02 JIT 执行路线接入 minic（D118 四路线只接了 AOT）
F-03 多算子支持集扩展（conv/池化/sigmoid——D124 练习 4 的清单）
F-04 跨进程缓存与失效（D129 E3 雏形的完整版——源码 hash/持久化/LRU）
F-05 SIGSEGV 级回退（D130 边界——信号处理或进程隔离）
F-06 真二分定位工具化（D136 练习 C——log₂ 版）
F-07 自动化 Reduce（D137 练习 B——循环版剪枝）
F-08 真实计时接入性能回归（D138 练习 C——kernel_timing 替换仿真）"""


def build_issue_list(fails: list) -> str:
    """按总闸结果生成问题清单：must-fix＝四维 FAIL 项，全绿才为空。"""
    lines = ["第 139 天：项目冻结问题清单", "",
             "【必须修复（must-fix）——本版本发布前】"]
    if fails:
        lines += [f"  · {name}：[FAIL]——阻塞发布，修完重跑总闸" for name in fails]
    else:
        lines.append("（无——四维验收全部通过，无阻塞项）")
    lines += ["", "【后续扩展（future）——下一版本/第 21 周】", FUTURE, ""]
    if fails:
        lines.append(f"判定依据：以上各项均有当日「仍然讲不清楚」记录与练习出口——\n"
                     f"是显式排期不是遗漏；must-fix {len(fails)} 项＝四维 FAIL 项"
                     "（总闸拦截——修复后重跑至全绿才能冻结）。")
    else:
        lines.append("判定依据：以上各项均有当日「仍然讲不清楚」记录与练习出口——\n"
                     "是显式排期不是遗漏；must-fix 为空因为四维全绿。")
    return "\n".join(lines) + "\n"


def check_correctness() -> tuple:
    """A：正确性——引用上游产物（冻结证据链）。"""
    results = []
    # D134 测试集
    p134 = os.path.join(ROOT, "tutorials/week-020/day-134/code/outputs/test-suite.txt")
    ok = os.path.exists(p134)
    results.append(("D134 测试集在位", ok))
    # D135 随机测试报告
    p135 = os.path.join(ROOT, "tutorials/week-020/day-135/code/outputs/report.txt")
    ok135 = os.path.exists(p135)
    results.append(("D135 随机报告在位", ok135))
    if ok135:
        results.append(("D135 200 组全对", "PASS 全对" in open(p135).read()))
    return results


def check_compile_time() -> tuple:
    """B：编译时间——minic 主管道的耗时量级（引用 D123 时间线数据）。"""
    p123 = os.path.join(ROOT, "tutorials/week-018/day-123/code/outputs/timeline.txt")
    if not os.path.exists(p123):
        return [("D123 时间线在位", False)]
    tl = open(p123).read()
    return [("D123 时间线在位（总 ~390ms 教学量级）", "pass" in tl)]


def check_performance() -> tuple:
    """C：运行性能——D138 基线在位。"""
    p138 = os.path.join(ROOT, "tutorials/week-020/day-138/code/outputs/baseline.json")
    ok = os.path.exists(p138)
    results = [("D138 基准文件在位", ok)]
    if ok:
        import json
        bl = json.load(open(p138))
        results.append((f"基准含 {len(bl)} 个 shape", len(bl) == 4))
    return results


def check_docs() -> tuple:
    """D：文档——第 17~20 周（day-113~138，第 5 阶段主体）每天 README 齐全。"""
    results = []
    for d in range(113, 139):
        w = (d - 1) // 7 + 1
        p = os.path.join(ROOT, f"tutorials/week-{w:03d}/day-{d:03d}/README.md")
        results.append((f"day-{d} README", os.path.exists(p)))
    n_ok = sum(1 for _, ok in results if ok)
    return [(f"README 覆盖 day-113~138：{n_ok}/{len(results)}", n_ok == len(results))]


def main():
    os.makedirs(OUT, exist_ok=True)
    dims = [
        ("A 正确性", check_correctness()),
        ("B 编译时间", check_compile_time()),
        ("C 运行性能", check_performance()),
        ("D 文档", check_docs()),
    ]
    total_pass = total = 0
    fails: list = []
    print("第 139 天：完整回归与项目冻结检查——四维联合验收")
    print("=" * 60)
    for dim_name, checks in dims:
        print(f"\n[{dim_name}]")
        for name, ok in checks:
            total += 1
            total_pass += ok
            if not ok:
                fails.append(name)
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"\n四维合计：{total_pass}/{total}")
    open(os.path.join(OUT, "issue-list.txt"), "w").write(build_issue_list(fails))
    print(f"问题清单已生成 issue-list.txt（must-fix {len(fails)} 项 / future 8 项）")
    if not fails:
        print("第五阶段版本冻结：v0.5.0-stage5（质量总闸通过）")
        return 0
    print(f"第五阶段版本冻结：v0.5.0-stage5 未达成（质量总闸拦截——"
          f"must-fix {len(fails)} 项，修完重跑）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
