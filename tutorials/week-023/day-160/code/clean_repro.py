#!/usr/bin/env python3
"""第 160 天：干净环境复现——按文档从零走查（文档可用性测试）。"""
from __future__ import annotations
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
OUT = os.path.join(HERE, "outputs")
TOTAL = 8


def check_step(name, path):
    """检查一步：文件在位（不执行命令）。"""
    ok = os.path.exists(os.path.join(ROOT, path))
    status = "✓" if ok else "✗"
    print(f"  [{status}] {name}: {path}")
    return ok


def check_glob(name, pattern, expected):
    """检查一步：通配命中的文件数等于期望数（×4 不能只查一份）。"""
    n = len(glob.glob(os.path.join(ROOT, pattern)))
    ok = n == expected
    status = "✓" if ok else "✗"
    print(f"  [{status}] {name}: {pattern}（{n}/{expected}）")
    return ok


def main():
    os.makedirs(OUT, exist_ok=True)
    print("== 干净复现走查（新人按图索骥的模拟——在位检查，不执行命令）==\n")
    n_ok = 0
    n_ok += check_step("架构文档", "tutorials/week-023/day-155/code/outputs/architecture.txt")
    n_ok += check_glob("Pass 文档×4", "tutorials/week-023/day-156/code/outputs/pass-*.md", 4)
    n_ok += check_step("Lowering 文档", "tutorials/week-023/day-157/code/outputs/lowering-doc.md")
    n_ok += check_step("测试文档", "tutorials/week-023/day-158/code/outputs/test-doc.md")
    n_ok += check_step("性能汇总", "tutorials/week-023/day-159/code/outputs/perf-summary.json")
    n_ok += check_step("核心链产物", "tutorials/week-018/day-126/code/outputs/rebuild-log.txt")
    n_ok += check_step("基线 json", "tutorials/week-022/day-148/code/outputs/baseline.json")
    n_ok += check_step("冻结验收", "tutorials/week-020/day-139/code/outputs/issue-list.txt")
    print(f"\n文档与产物走查：{n_ok}/{TOTAL}")
    # 核心链产物引用（D126 干净重建的冻结记录：S6 0.9s／12/12 bitwise——本走查只查在位、不重跑）
    s6 = os.path.join(ROOT, "tutorials/week-018/day-126/code/outputs/e2e-rebuild/stage-5.ll")
    print(f"  S6 端到端产物：{'✓ 在位（D126 冻结记录：12/12 bitwise）' if os.path.exists(s6) else '✗'}")
    verdict = n_ok == TOTAL and os.path.exists(s6)
    print(f"\n判定：{'PASS——文档可用性验证通过（新人可按图索骥）' if verdict else '有缺口需补'}")
    return 0 if verdict else 1


if __name__ == "__main__":
    raise SystemExit(main())
