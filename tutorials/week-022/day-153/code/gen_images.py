#!/usr/bin/env python3
"""第 153 天 3 张 SVG（01 三候选／02 适用条件／03 CE3 解剖）。种子 153。

（04-counterexample-flow.svg 为手工微调图，无生成脚本。）
"""
from __future__ import annotations
import math, os, random
import xml.sax.saxutils as su
random.seed(153)
BG = "#FDFBF6"; BORDER = "#E7DFCE"; INK = "#3B3B3B"; MUTED = "#6b6257"
ORANGE = "#E8A87C"; BLUE = "#A9C4D4"; GREEN = "#9CBF8E"; RED = "#C97B7B"
PURPLE = "#B8A7CE"
FONT = "'Comic Sans MS','Kaiti SC','KaiTi','STKaiti',cursive"
W, H = 1080, 760
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "images")

def jit(m=1.6): return random.uniform(-m, m)
def hand_rect(x, y, w, h, fill=BG, opacity=0.65, stroke=INK, sw=1.4):
    pts = [(x + jit(), y + jit()), (x + w + jit(), y + jit()),
           (x + w + jit(), y + h + jit()), (x + jit(), y + h + jit())]
    d = f"M {pts[0][0]:.1f},{pts[0][1]:.1f} "
    for i in range(4):
        a, b = pts[i], pts[(i+1) % 4]
        mx, my = (a[0]+b[0])/2 + jit(2.2), (a[1]+b[1])/2 + jit(2.2)
        d += f"Q {mx:.1f},{my:.1f} {b[0]:.1f},{b[1]:.1f} "
    return (f'<path d="{d} Z" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" '
            f'fill="{fill}" fill-opacity="{opacity}"/>')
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

def fig1():
    b = []
    b.append(text(W/2, 34, "性能反例：三个候选与一个意外发现（反例是「环境＋口径」的函数）", 14.5, bold=True))
    ces = [
        ("CE1 O2 小 shape 反例", "D125 C 驱动口径：慢 ~60% ✓\n本机 ctypes 口径：快 35%（悬置）\n→ 同版本同平台——先查口径！", ORANGE),
        ("CE2 引用对账（候选否决）", "README 曾称：1.7× 最差\n冻结数据：17.8×（最好）\n→ 引用要对冻结产物对账", BLUE),
        ("CE3 tile 负优化（铁证）", "160³ tile(64,64)：0.4×\n总计算量 ×3.24（每点 1~9 块）\n→ 比朴素慢 2.4 倍", RED),
    ]
    for i, (name, body, color) in enumerate(ces):
        x = 60 + i * 330
        b.append(hand_rect(x, 60, 300, 170, fill=color, opacity=0.32))
        b.append(text(x + 150, 88, name, 11.5, bold=True))
        for j, line in enumerate(body.split("\n")):
            b.append(text(x + 150, 112 + j*22, line, 9.5))
    # 意外发现
    b.append(hand_rect(60, 250, 960, 130, fill="#F5E9C8", opacity=0.85))
    b.append(text(W/2, 276, "今天最大的发现：「不复现」先查口径——反例是环境＋口径的函数", 13, bold=True))
    lines = [
        "D125 的 -O2 小 kernel 反例（C 驱动 kernel 级计时：慢 ~60%）与本机同版本同平台（都是 LLVM 23.1.5/macOS arm64）",
        "——版本归因不成立；混杂在计时口径：C 驱动 0.019µs vs 本日 ctypes 1.346µs（FFI 开销约为 kernel 本体 71 倍）",
        "——13ns 级 kernel 差异在 µs 级口径下不可见——本日结果不能证实/证伪反例（悬置）。",
        "教训：反例的适用条件必须带「环境＋口径」声明——复测先对齐口径，否则只是换了把尺子",
    ]
    for j, line in enumerate(lines):
        b.append(text(W/2, 302 + j*19, line, 10))
    # 底部
    b.append(hand_rect(60, 400, 960, 66, fill=PURPLE, opacity=0.25))
    b.append(text(W/2, 424, "没有反例的优化报告是广告，有反例的才是工程——", 12, bold=True))
    b.append(text(W/2, 448, "今天再加半句：反例也要带环境＋口径戳（版本/平台/计时口径）——跨口径复用反例与复用优化一样危险", 10))
    save("01-three-ces.svg", "".join(b), h=480)

def fig2():
    b = []
    b.append(text(W/2, 34, "适用条件文档（applicability.txt 的精华）", 16, bold=True))
    zones = [
        ("收益区（实测全正）", "≥32³ 的 7 个 shape 全正\nD152 冻结：2.5×~17.8×\n幅度非 K/计算量的单调函数", GREEN),
        ("未测区（测了再定）", "4×6×3 与 32³ 之间\n极小 shape 本周未测\n→ 无数据不下结论", ORANGE),
        ("反例区（环境＋口径绑定）", "极小 kernel（4×6×3）\nC 驱动口径慢 60%｜llc 分编快 ~30%\nctypes 口径测不出 → 带环境＋口径戳！", RED),
    ]
    for i, (name, body, color) in enumerate(zones):
        x = 60 + i * 330
        b.append(hand_rect(x, 60, 300, 160, fill=color, opacity=0.32))
        b.append(text(x + 150, 88, name, 11.5, bold=True))
        for j, line in enumerate(body.split("\n")):
            b.append(text(x + 150, 112 + j*22, line, 9.5))
    # 判据
    b.append(hand_rect(60, 240, 960, 100, fill="#F5E9C8", opacity=0.85))
    b.append(text(W/2, 266, "一行判据（定性）", 13, bold=True))
    b.append(text(W/2, 290, "展开的收益 ≈ K × 每圈控制开销；展开的代价 ≈ 代码体积增量 × 取指/缓存代价", 11.5))
    b.append(text(W/2, 316, "K 大且计算密集 → 收益胜；K 小且计算稀疏 → 代价胜——「大/小」的边界随环境与口径漂移（量了再定）", 10.5))
    # 明天
    b.append(hand_rect(60, 360, 960, 70, fill=BLUE, opacity=0.28))
    b.append(text(W/2, 386, "明天 D154 第 22 周复盘：瓶颈→假设→优化→验证→范围的完整闭环报告", 12, bold=True))
    b.append(text(W/2, 410, "本周的归因链全部走完——五步每步都有实测数据，从 21.95ms 到「什么时候不该优化」的边界文档", 10.5))
    save("02-applicability.svg", "".join(b), h=450)

def fig3():
    b = []
    b.append(text(W/2, 34, "CE3 主案例解剖：教学 tile 为什么负优化", 16, bold=True))
    b.append(hand_rect(60, 60, 460, 280, fill=RED, opacity=0.25))
    b.append(text(290, 86, "现象与机制", 13, bold=True))
    lines = [
        "现象：160³ tile(64,64) = 70.03ms",
        "      朴素 O0 = 29.52ms → 0.4×（慢 2.4 倍）",
        "",
        "机制：点循环从块内起点到全局边界",
        "      每点被 1~⌈M/TM⌉² 个块重复计算",
        "      tile=(64,64)：每点 1~9 块",
        "      → 总计算量 3.24×",
        "      tile=(16,16)：每点 1~100 块",
        "      → 总计算量 30.25×（637.41ms）",
        "",
        "代价对比：复用省的访存（常数因子——",
        "          教学版几乎未兑现）＜ 重复付的计算",
        "          （3.24~30.25×）——代价压倒收益",
    ]
    y = 112
    for line in lines:
        if line:
            b.append(text(290, y, line, 10.5, mono=("×" in line or "ms" in line),
                          fill=RED if "×" in line and "复用" not in line else INK))
        y += 19
    b.append(hand_rect(560, 60, 460, 280, fill="#F5E9C8", opacity=0.85))
    b.append(text(790, 86, "适用条件与教训", 13, bold=True))
    lines2 = [
        "适用条件（tile 化有益的前提）：",
        "  ① 块内边界完整（min 钳制——无重复）",
        "  ② 块内数据装得下 cache（复用真实发生）",
        "  ③ 重复率 = 1（每点恰好一次）",
        "",
        "教学版的教训：",
        "  · D146 验收 10/10 全过——机制正确",
        "  · D151 实测 0.4×——性能负优化",
        "  · 「正确」与「快」是两个独立维度",
        "  · 性能验收（D146 ④）当时用产物差异",
        "    代替了性能对照——这个妥协的账今天结清",
    ]
    y = 112
    for line in lines2:
        if line:
            b.append(text(790, y, line, 10.5))
        y += 19
    save("03-ce3-anatomy.svg", "".join(b), h=370)

if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
