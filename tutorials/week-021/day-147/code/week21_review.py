#!/usr/bin/env python3
"""第 147 天：第 21 周复盘——删代码日＋每周模板账本＋引用式自检。"""
from __future__ import annotations
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
WEEK = os.path.abspath(os.path.join(HERE, "..", ".."))

LEDGER = """第 21 周账本（每周模板）

本周目标：扩展方向——块循环 Tiling 的 minic 化（「动态 Shape＋自动
          调度」轻量组合的最后一块，future F-01）。

本周可运行产出：块循环生成器 v1/v2＋校验（block_tile.py＋
          constraints.py 合计约 340 行：块循环壳＋参数校验）；
          四个集成点打通（tile 端到端/(shape,tile) 分发 key/fuzz 扩容/
          全管道数值）；正式验收 10/10（正 5/负 3/边 2）＋D141 标准 5/5。

新增测试数量：10 例正式＋30 组 fuzz＋3 极端＋5 负例＝48 项判定
          （口径＝按判定执行次数计——D146 的负 3/边 2 含对 D144
          负例/极端的复测；按不同用例去重约 43 例。与 D146 收官的
          「10＋233（含 fuzz 230）」是两种口径：那边计 fuzz 不计
          负例 5、这边计负例 5 不计 D146 的 fuzz 200——对账先对
          口径）。

最重要的一个技术问题：扩展是否真正增强了项目主线——还是增加了
          无关复杂度？

问题根因：扩展的诱惑是"顺便多做点"——范围失控是第一死因；判断的
          标准是"它让已有能力更强还是让系统更乱"。

如何验证修复：主线检验三问——块循环让 minic 的能力更强了吗
          （tile 从空变量变真参数——是）；它依赖/破坏了已有功能吗
          （没有——tile=None 口径＝不启用块循环走朴素 kernel：D145
          红线朴素 IR 与 D124 冻结产物逐字节一致＋执行全对；D146
          朴素口径实测 PASS；v0.5.0 总闸（D139 freeze_check.py）
          回跑四维 7/7 全绿）；删掉它项目会缺什么（性能差异的可
          测性——D146 kernel_timing 实测朴素 0.073 vs tile 0.231
          µs/次（3.2×），D153 归因的实验基础）。

一个优化前后对照：D125 时空变量（tile 不影响产物）→ 今天 tile 改变
          产物（phi 7 vs 4）＋数值全对＋分发可用——--tile 参数从
          装饰变成功能。

能脱稿回答的问题：选型判据（衔接＞相关性＞成本）；蓝图先行（形态
          合法才施工）；幂等论证的正确前提（每块独立算同值——k0 bug
          的教训）；组合是新的失败面；5/3/2 三面验收；标准先行。

仍然讲不清楚的问题：块内边界完整版的 min 钳制 IR 表达（教学边界）；
          tile 的自动搜索接入（D106~D111 与 minic 的接口）；
          双缓冲在 CPU 教学版的可测性（L1 全命中——测不出收益）。

下周唯一核心目标：性能归因（D148~D154）——选择慢用例、建立基线、
          拆解编译/运行开销、Roofline 瓶颈分析、有依据的优化、
          跨 Shape 验证、构造反例、完整性能报告——块循环 Tiling
          正好是第 22 周的实验素材。
"""

CLEANUP = """删代码日清单（计划条目："删除未被使用的实验分支和临时代码"）

检查对象：第 21 周的四个代码目录（D143~D146）
检查标准：文件被 README/测试引用＝保留；否则＝删除候选

保留（被引用）：
  · block_tile.py（D143 生成器 v1——README 5.2 引用）
  · constraints.py（v2 生成器＋校验——D145/146 复用）
  · integrate.py / accept.py（集成与验收——D146 的主产出）

删除候选（引用检查实测抓到 1 个）：
  · day-143/code/design_impl.py——D142 施工图的快照副本：D143~D146
    的 README 零引用、无代码 import（D143 的 run_all.sh 只跑
    block_tile.py）。删除它不碰任何管道；当日处置＝保留为快照
    并如实入账，是否清理由你按引用检查口径决定。

结论：四个主文件零残留＋一处零引用快照副本入账——每天都是
      "完成即验收"的节奏，没有留下半成品。（诚实声明：这是节奏
      红利不是设计必然——D142 的"先窄后宽"纪律直接避免了分支累积。）
"""

LEDGER_FIELDS = ("本周目标", "本周可运行产出", "新增测试数量",
                 "最重要的一个技术问题", "问题根因", "如何验证修复",
                 "一个优化前后对照", "能脱稿回答的问题",
                 "仍然讲不清楚的问题", "下周唯一核心目标")

KEEP_FILES = ("day-143/code/block_tile.py",
              "day-144/code/constraints.py",
              "day-145/code/constraints.py",
              "day-146/code/constraints.py",
              "day-145/code/integrate.py",
              "day-146/code/accept.py")


def read_report(rel):
    try:
        with open(os.path.join(WEEK, rel), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "week-ledger.txt"), "w").write(LEDGER)
    open(os.path.join(OUT, "cleanup.txt"), "w").write(CLEANUP)
    r145 = read_report("day-145/code/outputs/report.txt")
    r146 = read_report("day-146/code/outputs/report.txt")
    checks = [
        ("账本 10 问（模板字段齐全）",
         all(f in LEDGER for f in LEDGER_FIELDS)),
        ("主线检验三问（证据链在位）",
         "phi 7 vs 4" in r146 and "10/10" in r146
         and "[PASS] 红线：朴素路径零变化" in r145
         and "tile=None 口径" in r146 and "kernel_timing" in r146),
        ("删代码清单（主文件在位）",
         all(os.path.isfile(os.path.join(WEEK, f)) for f in KEEP_FILES)),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
