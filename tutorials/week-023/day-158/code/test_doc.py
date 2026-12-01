#!/usr/bin/env python3
"""第 158 天：测试文档——金字塔＋运行命令＋覆盖与缺口。"""
from __future__ import annotations
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

DOC = """# minic 测试文档

## 怎么验证这个项目是对的（一页答案）

### 测试金字塔
  L3 端到端（慢·总闸）：输入图→执行→golden——D124 的 12/12 bitwise
  L2 IR 文本（中·锁行为）：D123 改写记录（每条 pass 前后 IR）
  L1 单元（快·定位准）：D134 的 16 例正反集＋D135 的 200 组随机

### 一键回归
  全部测试：逐日 run_all.sh（day-029 起陆续提供，day-95 起每天都有）
  核心链：day-126（干净重建 5/5）
  性能基线：day-148（baseline.json 可复现）
  四维验收：day-139（7/7 冻结检查）

### 覆盖范围
  正确性：图优化（S1 正反集 16 例·五类组件——闸0/2/4 占 8、闸1/3 未专列）｜
          循环生成（fuzz 200 组随机 shape＋D145 30 组×轮换 tile）｜
          Lowering（七 pass＋胶水 0）｜执行（AOT 12/12 bitwise）｜
          分发（命中/miss/回退/拒收（E301）四路径——D129 8/8＋D130 6/6）｜内存（池 99% 复用）
  性能：基准（160³ 五要素）｜分布（7 shape 2.5~17.8×）｜反例（环境戳）
  诊断：E1xx×7｜E2xx×6｜E3xx×3（拒收/现场/结构化）

### 当前缺口（诚实清单）
  · 块内边界的完整 tile（future F-01 后续——教学版 0.3× 已记录）
  · 并发测试（BufferPool 的锁——D131 练习）
  · JIT 接入管线端到端（D118 四路线含 JIT 已 12/12；管线只接 AOT——future F-02）
  · 性能回归的自动化 CI（D138 引擎在、无定时触发）

### 数字总账
  第 18 周 108 项｜第 19 周 40 项｜第 20 周 25 项｜第 21 周 48 项｜
  第 22 周 ~30 项——总计 ≈250 项 PASS 判定
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "test-doc.md"), "w").write(DOC)
    checks = [
        ("金字塔三层", "L3" in DOC and "L2" in DOC and "L1" in DOC),
        ("一键命令", "run_all" in DOC),
        ("覆盖+缺口", "覆盖范围" in DOC and "缺口" in DOC),
        ("总账数字", "250" in DOC),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
