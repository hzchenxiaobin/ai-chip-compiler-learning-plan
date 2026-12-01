#!/usr/bin/env python3
"""生成第 125 天（优化开关对照实验）的 3 张手绘 sketch 风 SVG 图。

数字来自 outputs/report.txt 与 benefit-table.json 真实运行
（2026-11-14，macOS arm64，LLVM 23.1.5）。固定随机种子 125。
"""
from __future__ import annotations

import math
import os
import random
import xml.sax.saxutils as su

random.seed(125)

BG = "#FDFBF6"
BORDER = "#E7DFCE"
INK = "#3B3B3B"
MUTED = "#6b6257"
ORANGE = "#E8A87C"
BLUE = "#A9C4D4"
GREEN = "#9CBF8E"
RED = "#C97B7B"
PURPLE = "#B8A7CE"
FONT = "'Comic Sans MS','Kaiti SC','KaiTi','STKaiti',cursive"

W, H = 1080, 760
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "images")


def jit(m=1.6):
    return random.uniform(-m, m)


def hand_rect(x, y, w, h, fill=BG, opacity=0.65, stroke=INK, sw=1.4, dash=None):
    pts = [(x + jit(), y + jit()), (x + w + jit(), y + jit()),
           (x + w + jit(), y + h + jit()), (x + jit(), y + h + jit())]
    d = f"M {pts[0][0]:.1f},{pts[0][1]:.1f} "
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        mx, my = (a[0] + b[0]) / 2 + jit(2.2), (a[1] + b[1]) / 2 + jit(2.2)
        d += f"Q {mx:.1f},{my:.1f} {b[0]:.1f},{b[1]:.1f} "
    dd = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<path d="{d} Z" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" '
            f'fill="{fill}" fill-opacity="{opacity}"{dd}/>')


def arrow(x1, y1, x2, y2, stroke=INK, sw=1.8, dash=None, label=None):
    dd = f' stroke-dasharray="{dash}"' if dash else ""
    mx, my = (x1 + x2) / 2 + jit(2.0), (y1 + y2) / 2 + jit(2.0)
    ang = math.atan2(y2 - y1, x2 - x1)
    hx, hy = x2 - 9 * math.cos(ang), y2 - 9 * math.sin(ang)
    a1 = (hx + 5 * math.cos(ang + 2.7), hy + 5 * math.sin(ang + 2.7))
    a2 = (hx + 5 * math.cos(ang - 2.7), hy + 5 * math.sin(ang - 2.7))
    d = (f"M {x1 + jit():.1f},{y1 + jit():.1f} Q {mx:.1f},{my:.1f} "
         f"{x2:.1f},{y2:.1f} M {a1[0]:.1f},{a1[1]:.1f} L {x2:.1f},{y2:.1f} "
         f"L {a2[0]:.1f},{a2[1]:.1f}")
    out = (f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" '
           f'stroke-linecap="round" fill="none"{dd}/>')
    if label:
        out += text((x1 + x2) / 2, (y1 + y2) / 2 - 8, label, 10.5, MUTED)
    return out


def text(x, y, s, size=13, fill=INK, anchor="middle", bold=False, mono=False):
    s = su.escape(s)
    wt = ' font-weight="bold"' if bold else ""
    fam = "'Courier New',monospace" if mono else FONT
    return (f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}"{wt}>{s}</text>')


def svg_open(w=W, h=H):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">'
            f'<rect x="4" y="4" width="{w-8}" height="{h-8}" rx="14" '
            f'fill="{BG}" stroke="{BORDER}" stroke-width="2"/>')


def save(name, body, w=W, h=H):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(svg_open(w, h) + body + "</svg>\n")
    print("生成", name)


# ── 图 1：四组对照矩阵 ──
def fig1():
    b = []
    b.append(text(W/2, 34, "四组开关对照：正确性全过、规模有痕、性能有反例", 16, bold=True))

    # 四组卡片
    groups = [
        ("A 无优化", "--no-fuse", "图 7 节点\nfused ✗（matmul/add/relu 分立）\n清理保留（管道前提）", RED),
        ("B 仅图优化", "默认 S1", "图 5 节点\nfused ✓（融合生效）\nLowering 不跑 -O2", ORANGE),
        ("C 图+Tiling", "B + tile", "同 B（tile 配置相同且\nS2 不读 tile 字段——\n产物必然相同，见 3.3）", BLUE),
        ("D 完整优化", "B + LLVM -O2", "图 5 节点＋opt -O2\nfmul 1→6（k 全展开）\nphi 4→1（k/j 展开只留 i）", GREEN),
    ]
    gw, gh, ggap = 240, 170, 20
    gx0 = (W - (gw*4 + ggap*3)) / 2
    for i, (name, sw, desc, color) in enumerate(groups):
        x = gx0 + i * (gw + ggap)
        b.append(hand_rect(x, 56, gw, gh, fill=color, opacity=0.42))
        b.append(text(x + gw/2, 80, name, 13, bold=True))
        b.append(text(x + gw/2, 98, sw, 9.5, mono=True, fill=MUTED))
        for j, line in enumerate(desc.split("\n")):
            b.append(text(x + gw/2, 120 + j*16, line, 9.5))
    # 正确性带
    b.append(hand_rect(gx0, 240, gw*4 + ggap*3, 40, fill=GREEN, opacity=0.5))
    b.append(text(W/2, 264, "正确性：A/B/C/D 四组全部 12/12 bitwise ✓（对照实验的合法性前提）", 12, bold=True))

    # 中：产物规模表
    b.append(text(W/2, 316, "产物规模对照（编译期的优化痕迹——benefit-table.json）", 14, bold=True))
    rows = [
        ("A 无优化", "7 节点", "111 行", "1", "4", "（add/relu 独立但同循环展开）"),
        ("B 仅图优化", "5 节点", "111 行", "1", "4", "（S2 共用同一条生成路径）"),
        ("C 图+Tiling", "5 节点", "111 行", "1", "4", "（tile 未被消费）"),
        ("D 完整优化", "5 节点", "111→177 行", "1→6", "4→1", "（-O2：k/j 全展开、只留 i）"),
    ]
    y = 336
    b.append(text(180, y, "组", 10.5, bold=True)); b.append(text(300, y, "图节点", 10.5, bold=True))
    b.append(text(420, y, ".ll 行", 10.5, bold=True)); b.append(text(540, y, "fmul", 10.5, bold=True))
    b.append(text(620, y, "phi", 10.5, bold=True)); b.append(text(800, y, "备注", 10.5, bold=True))
    y += 16
    for name, nodes, lines, fmul, phi, note in rows:
        color = GREEN if name.startswith("D") else BLUE
        b.append(hand_rect(120, y, 840, 34, fill=color, opacity=0.3))
        b.append(text(180, y + 22, name, 10.5, bold=True))
        b.append(text(300, y + 22, nodes, 10.5))
        b.append(text(420, y + 22, lines, 10.5))
        b.append(text(540, y + 22, fmul, 10.5, mono=True))
        b.append(text(620, y + 22, phi, 10.5, mono=True))
        b.append(text(800, y + 22, note, 9, fill=MUTED))
        y += 40

    # 下：kernel 计时
    b.append(text(W/2, y + 20, "kernel 级计时（D118 挂账兑付：同进程 20000 次均值）", 14, bold=True))
    y0 = y + 40
    bars = [("O0 循环版", 0.019, GREEN), ("O2 展开版", 0.032, RED)]
    max_us = 0.035
    for i, (name, us, color) in enumerate(bars):
        bx = 260 + i * 320
        bw = (us / max_us) * 240
        b.append(hand_rect(bx, y0, bw, 28, fill=color, opacity=0.55))
        b.append(text(bx - 10, y0 + 19, name, 10.5, anchor="end"))
        b.append(text(bx + bw + 8, y0 + 19, f"{us:.3f} µs/次", 10))
    b.append(text(W/2, y0 + 52, "性能反例：展开版更慢约 60%~70%！——教学 kernel（4×6×3）太小，", 11.5, fill=RED, bold=True))
    b.append(text(W/2, y0 + 70, "循环开销本就低——归因与口径要绑定（malloc 常量成本、平台差异——详见 3.4 与图 3）", 10.5, MUTED))
    save("01-overview.svg", "".join(b), h=y0 + 90)


# ── 图 2：对照实验的方法论 ──
def fig2():
    b = []
    b.append(text(W/2, 34, "对照实验方法论：控制变量、口径声明、反例的价值", 16, bold=True))

    # 左：控制变量设计
    b.append(hand_rect(50, 60, 480, 240, fill=BLUE, opacity=0.3))
    b.append(text(290, 84, "控制变量的三层设计", 13, bold=True))
    items = [
        ("层 1：管道级", "四组共享 S0/S2/S4/S5/S6 同一实现——\n唯一变量是 S1 开关与 -O2（组 D）", GREEN),
        ("层 2：数据级", "四组用同一份 A/B/bias（D118 手算友好数据）\n与同一份 golden（k 序参考）", ORANGE),
        ("层 3：环境级", "同机同进程族计时（fork 自同一 parent）、\n20000 次取均值、三轮复测", RED),
    ]
    y = 104
    for title, body, color in items:
        b.append(hand_rect(70, y, 440, 56, fill=color, opacity=0.25))
        b.append(text(90, y + 20, title, 11, bold=True, anchor="start"))
        for j, line in enumerate(body.split("\n")):
            b.append(text(90, y + 36 + j*14, line, 9, anchor="start"))
        y += 64
    b.append(text(290, y + 12, "对照组的合法性前提：每组都必须跑通（D124 的", 10, MUTED))
    b.append(text(290, y + 28, "-O0 教训——「关到跑不了」的对照组没有数据）", 10, MUTED))

    # 右：口径清单
    b.append(hand_rect(560, 60, 470, 240, fill=ORANGE, opacity=0.3))
    b.append(text(795, 84, "每个数字的口径（今天的四份声明）", 13, bold=True))
    decls = [
        ("图节点数", "S1 终图的节点计数（census 口径）"),
        (".ll 行数/fmul/phi", "stage-5.ll 的文本统计（LLVM IR）"),
        ("kernel µs/次", "同进程 20000 次均值、CLOCK_MONOTONIC\n（计时二进制＝单次 clang -O2 同编 .ll＋驱动）"),
        ("正确性", "12/12 bitwise（k 序 golden——D124 口径）"),
    ]
    y = 108
    for name, desc in decls:
        b.append(hand_rect(580, y, 430, 44, fill=BG, opacity=0.9))
        b.append(text(600, y + 18, name, 10.5, bold=True, anchor="start"))
        for j, line in enumerate(desc.split("\n")):
            b.append(text(600, y + 32 + j*13, line, 8.8, anchor="start", fill=MUTED))
        y += 50

    # 下：反例分析
    b.append(text(W/2, 330, "性能反例解剖：为什么 -O2 更慢？", 14, bold=True))
    b.append(hand_rect(50, 350, 980, 180, fill=RED, opacity=0.25))
    left = [
        "事实：O2（fmul 1→6 全展开）= 0.032 µs",
        "      O0（循环版）       = 0.019 µs",
        "      展开版慢约 60%~70%，三轮复测稳定",
        "",
        "归因（诚实版——一条已被证伪）：",
        "  kernel 太小（72 MAC）循环开销占比低——",
        "  只是候选解释（malloc(48) 常量成本未剥离）",
        "  「展开不创造 ILP」不成立：k 展开后的独立",
        "  乘法被 SLP 向量化（6 条 fmul <4 x float>）",
    ]
    right = [
        "证据：.ll 111 行（循环）→ 177 行（展开）",
        "      代码膨胀 +59%（汇编只留档 O0 版 129 行）",
        "",
        "边界（平台/口径绑定）：",
        "  另一台 aarch64＋LLVM 18＋llc 分编口径复测：",
        "  方向相反（O2 快约 30%）——反例不是普适规律",
        "",
        "判据：「同一机器＋同一工具链＋同一编译口径",
        "量出来的相对差」，不是「级别越高越好」",
        "——D96/D153 的主题。",
    ]
    for j, line in enumerate(left):
        b.append(text(90, 374 + j*18, line, 10, anchor="start"))
    for j, line in enumerate(right):
        b.append(text(560, 374 + j*18, line, 10, anchor="start"))
    b.append(arrow(500, 440, 550, 440, sw=1.4))

    b.append(hand_rect(50, 548, 980, 48, fill="#F5E9C8", opacity=0.8))
    b.append(text(W/2, 570, "对照实验的最大收获不是「哪组快」——是反例本身：优化不是免费的，每层收益都要量出来", 11.5, bold=True))
    b.append(text(W/2, 590, "面试口径：做过的优化里，有没有量出来是负收益的？（有——今天这例，说明你真的量过）", 10.5, MUTED))
    save("02-mechanism.svg", "".join(b), h=620)


# ── 图 3：阶段收益表与本周收官 ──
def fig3():
    b = []
    b.append(text(W/2, 34, "阶段收益表：四组×四指标——以及第 18 周收官预览", 16, bold=True))

    # 收益表
    b.append(text(W/2, 62, "阶段收益表（benefit-table.json 的可视化）", 13.5, bold=True))
    cols = ["组", "开关配置", "图节点", ".ll 行", "fmul", "phi"]
    data = [
        ("A", "--no-fuse", "7", "111", "1", "4"),
        ("B", "融合开", "5", "111", "1", "4"),
        ("C", "B+tile", "5", "111", "1", "4"),
        ("D", "B+O2", "5", "111→177", "1→6", "4→1"),
    ]
    x0, y0 = 220, 84
    cw = [50, 150, 90, 110, 80, 60]
    # 表头
    xx = x0
    for i, c in enumerate(cols):
        b.append(hand_rect(xx, y0, cw[i], 30, fill=BLUE, opacity=0.5))
        b.append(text(xx + cw[i]/2, y0 + 20, c, 10.5, bold=True))
        xx += cw[i] + 4
    # 数据行
    for r, row in enumerate(data):
        xx = x0
        color = GREEN if row[0] == "D" else (RED if row[0] == "A" else BLUE)
        for i, cell in enumerate(row):
            b.append(hand_rect(xx, y0 + 34 + r*36, cw[i], 32, fill=color, opacity=0.3))
            b.append(text(xx + cw[i]/2, y0 + 34 + r*36 + 21, cell, 10,
                          mono=(i >= 2), bold=(i == 0)))
            xx += cw[i] + 4
    b.append(text(W/2, y0 + 34 + 4*36 + 12, "注：kernel µs 不在 benefit-table.json（TP1/TP4 独立对照——TP4 的 O2 计时用 stage-5-O2.ll，是反例值）；C 与 B 的 tile 配置相同且未被消费、同产物", 10, fill=MUTED))

    # 中：三个结论
    b.append(text(W/2, y0 + 210, "从收益表读出的三个结论", 13.5, bold=True))
    conclusions = [
        ("① 融合的收益在图不在循环", "A→B：图 7→5 节点（少两个中间结果）但 .ll 不变——\n零差异是 S2 共用同一条生成路径的构造性结果；\n融合收益是「少存取中间缓冲」（HBM 流量），\n教学规模没有这笔流量可省（D72 的账本）", GREEN),
        ("② 教学规模下 tile 是空变量", "B→C：C 的 tile 与 B 相同（都填 (2,3,6)）且 S2\n不读 tile 字段——产物相同是必然结果；\ntile 收益要「块级复用」才有（真实 Tiling D91~97）", BLUE),
        ("③ -O2 的双刃剑（反例绑定口径）", "C→D：fmul 1→6（k/j 全展开、独立乘法被 SLP\n向量化）但 kernel 慢约 60%~70%——方向绑定\n机器＋工具链＋口径（见 3.4）；判据是同口径\n量出来的相对差", RED),
    ]
    y = y0 + 230
    for title, body, color in conclusions:
        b.append(hand_rect(70, y, 940, 76, fill=color, opacity=0.3))
        b.append(text(100, y + 22, title, 11.5, bold=True, anchor="start"))
        for j, line in enumerate(body.split("\n")):
            b.append(text(360, y + 20 + j*15, line, 9.5, anchor="start"))
        y += 84

    # 底：第 18 周收官
    b.append(text(W/2, y + 16, "第 18 周收官：统一编译入口完成", 13.5, bold=True))
    week = [("D120", "CLI 骨架", "25/25"), ("D121", "S1 图优化", "25/25"),
            ("D122", "S2~S5", "25/25"), ("D123", "可观测", "12/12"),
            ("D124", "端到端", "11/11"), ("D125", "对照实验", "10/10"),
            ("D126", "复盘", "明天")]
    dw, dgap = 130, 14
    dx0 = (W - (dw*7 + dgap*6)) / 2
    for i, (d, name, note) in enumerate(week):
        x = dx0 + i * (dw + dgap)
        color = PURPLE if d == "D126" else GREEN
        b.append(hand_rect(x, y + 36, dw, 60, fill=color, opacity=0.4))
        b.append(text(x + dw/2, y + 56, d, 11.5, bold=True))
        b.append(text(x + dw/2, y + 72, name, 9.5))
        b.append(text(x + dw/2, y + 88, note, 9, MUTED))
    save("03-example.svg", "".join(b), h=y + 110)


if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
