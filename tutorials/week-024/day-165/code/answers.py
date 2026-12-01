#!/usr/bin/env python3
"""第 165 天：Tiling、内存与性能的两份标准回答。"""
from __future__ import annotations
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

ANSWERS = {
"Tile 由什么决定": """## 结论
  三个约束的三角：片上容量（装不装得下）、数据复用（省多少搬运）、
  边界代价（余数 tile 的额外开销）——Tile 是三者的平衡点。
## 机制
  类比：搬家用箱子大小——太大（装不下电梯）/太小（搬运次数多/箱子
  本身的开销）/合适（一趟搬完且不空载）。
## 项目例子（本仓库实测）
  D101 的五项记账（A/B×2＋C＋bias＋staging——×2 只加在 DMA 流入项、
  C 恒 ×1）；D104 的闸门（128³ fp32·双缓冲 328,192 B＞预算 262,144 B
  拒收）；D143~146 的 tile 参数化（validate_tile 五负例＋三极端）；
  D151 的反例（教学 tile 0.4×——重复计算吃掉复用——完整版块内
  边界是前提）。
## 限制
  CPU 版的块复用收益有两层折扣：教学 tile 的重复计算是 0.4× 反例的
  真因（完整版块内边界是前提——D151 选做 A 的真检验）；硬件 cache
  也会部分吸收流量（160³ 工作集约 307 KB、由 L2 兜住——D101 的
  口径）——是削弱不是测不出。显式 SRAM 的复用与双缓冲账本见
  D101/D103（D100 的片外工作区规划）。
""",
"如何判断计算或访存瓶颈": """## 结论
  用 Roofline：算术强度 AI=FLOP/Byte 与机器拐点 AI*=峰值算力/带宽
  对照——AI<AI* 访存受限、AI>AI* 计算受限；但两个屋顶都远时是
  第三种：执行效率瓶颈。
## 机制
  类比：判断快递慢是包装慢（计算）还是运输慢（访存）——算日均
  单量比（AI）与车队/仓库的容量比（拐点）。都远低于极限？那是
  分拣流程慢（执行效率）。
## 项目例子（本仓库实测）
  D150 的 160³ 分析：AI（最坏）=0.25、拐点 1.0——实测 0.373GF 离
  计算屋顶 134×、离访存屋顶（最坏）33×——两个都远→执行效率瓶颈
  （循环控制/地址计算等指令开销稀释有效算力）；D151 的验证（O2
  循环优化 5.4×——消除开销的收益证明定性正确）。
## 限制
  屋顶数字要同口径（教学版用单核量级的保守估算 50GF/50GB/s——
  不用营销峰值）；AI 的访存量估算有最坏/带 cache 两种口径（33.0/
  16.6 MB——AI 0.25/0.49，差约 2×；本例两口径都远离两屋顶）。
""",
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for i, (q, a) in enumerate(ANSWERS.items()):
        open(os.path.join(OUT, f"answer-{i}.md"), "w", encoding="utf-8").write(f"# {q}\n\n{a}")
        for seg in ("## 结论", "## 机制", "## 项目例子", "## 限制"):
            assert seg in a
    print("两份标准回答：Tile 三角＋五项记账｜Roofline 三分支＋实测对照")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
