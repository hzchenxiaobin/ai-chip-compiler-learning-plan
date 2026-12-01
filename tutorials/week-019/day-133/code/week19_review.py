#!/usr/bin/env python3
"""第 133 天：第 19 周复盘——职责迁移表＋每周模板账本。

主交付：D127 审计表的前后对照——一周翻了五格：
  Shape 确定     COMPILE  → RUNTIME  （D128）
  Kernel 选择    COMPILE  → SPLIT    （D129 两层分发）
  内存释放       NONE     → RUNTIME  （D131 池）
  Kernel 缓存    NONE     → 雏形     （D129 E3）
  错误恢复       COMPILE  → COMPILE+RUNTIME（D130 回退链：编译期诊断保留，
                                    运行期回补位）
  同步           IMPLICIT → 显式化路径（D132）
"""
from __future__ import annotations

import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

MIGRATION = """第 19 周：职责迁移表（D127 审计 → 今天）

决策点              周一(D127)    周五(今天)      翻转日    证据
─────────────────────────────────────────────────────────────────
Shape 确定          COMPILE       RUNTIME        D128     memref<?x?x>＋dim 读回
                                                              一份 .ll 三 shape
Stride/布局         COMPILE       COMPILE        —        未动（教学取舍）
Tile 参数           COMPILE       COMPILE        —        未动（D125 空变量）
Kernel 选择         COMPILE       SPLIT          D129     两层分发＋fmul 2→18
内存分配            RUNTIME       RUNTIME        —        语义不变＋池化（D131）
内存释放            NONE          RUNTIME        D131     BufferPool.destroy
输入搬运            CALLER        CALLER         —        未动
同步                IMPLICIT      显式化路径      D132     Stream/Event 仿真
验证                TEST          TEST           —        未动
Kernel 缓存        NONE          雏形           D129     幂等 register
错误诊断与恢复      COMPILE       COMPILE+RUNTIME D130    E301/E302/E303
─────────────────────────────────────────────────────────────────
翻转统计：5 格实质翻转＋1 格路径清晰（同步）
         ＋3 格保持（教学取舍的诚实记录）＋2 格不变（分配/验证）
         ＝ 11 决策点

「为什么动态 Shape 不只是把常量改成变量」——第 19 周的标准回答：
  不是一格翻转——是一串涟漪（D128 六件事：签名/读回/分配/边界/验证/性能语义），
  且每格翻转要配平三件事（D129 特化拿性能＋D130 回退兜正确＋D131 池管内存）——
  动态化的完整成本是「整个 Runtime 层」，不是改个类型标注。
"""

LEDGER = """第 19 周账本（每周模板）

本周目标：Runtime 与动态 Shape——职责审计、运行期参数、静态特化、
          通用回退、内存分配与复用、异步与同步模型。

本周可运行产出：D127 职责审计表（11 决策点×三重证据）；
          D128 动态签名（memref<?x?x>＋一份 .ll 吃三种 shape＋
          优化空间收缩——D129 E1 实测 fmul 18→2，标量乘法条数）；
          D129 两层分发（Dispatcher＋特化 fmul 2→18＋缓存雏形＋
          产物大小记录）；D130 四级降级链
          （E301 校验/E302 回退/E303 上抛＋三件套齐）；D131 BufferPool
          （hit 99%、分配量 100 倍差＋malloc 债务结清）；D132 Stream/Event
          仿真（launch 0.01ms＋双 stream 1.4×＋池化×异步竞争分析）。

新增测试数量：40 项判定（D127×9、D128×5、D129×8、D130×6、
          D131×6、D132×6）——全部 PASS。

最重要的一个技术问题：Compiler 与 Runtime 的边界怎么划——动态化
          的完整成本是什么？

问题根因：静态派（COMPILE 全固化）性能好但每 shape 编一次；动态派
          灵活但优化空间收缩（fmul 18→2）＋要自建运行时保障
          （校验/回退/内存/同步）。

如何验证修复：D128 双版对照（代价量化：.ll +9%＝头部 +6 行＋
          循环体 +3 行；循环体 phi/fmul 计数不变——边界与地址
          计算指令实际有差异）；D129 特化收益（fmul 2→18）；
          D130 四路径实测；D131 池化
          99% 复用；D132 三场景同步点标注——每格翻转都有实测数字。

一个优化前后对照：动态版 O2 fmul=2/phi=10 vs 特化版 O2 fmul=18/
          phi=1——同一优化器、9 倍产出差——特化的本质是把运行期
          才知道的事实提前告诉优化器（确定性是燃料）。

能脱稿回答的问题：审计三重证据法；动态 Shape 六件事；两层分发架构；
          回退三共性（有底/可见/底会破）；池化的生命周期三层；
          异步五映射；「为什么动态 Shape 不只是把常量改成变量」
          （见 migration-table.txt 末尾的标准回答）。

仍然讲不清楚的问题：每条配去向（已知未知是路线图，不是负债表）——
          块循环 Tiling 的 minic 化（D125 证实教学版不消费——
          去向：第 20 周后的第六阶段扩展方向）；
          跨进程缓存的失效与持久化（去向：工程版——教学版单进程
          不涉及）；
          SIGSEGV 级回退的工程实现（去向：工程版——信号处理或
          进程隔离，D130 的边界声明）；
          多 stream 调度策略（优先级/依赖感知）（去向：真实设备
          验证——仿真只保语义，D132 的边界声明）。

下周唯一核心目标：测试、调试与回归体系（D134~D140）——IR/Pass
          测试整理、随机 Shape 正确性、Pass 二分定位、最小失败用例、
          性能回归测试、完整回归与冻结——为项目收口做质量地基。
"""


TEN_QUESTIONS = ["本周目标", "本周可运行产出", "新增测试数量", "最重要的一个技术问题",
                 "问题根因", "如何验证修复", "一个优化前后对照", "能脱稿回答的问题",
                 "仍然讲不清楚的问题", "下周唯一核心目标"]

BEFORE_VALUES = {"COMPILE", "RUNTIME", "NONE", "SPLIT", "IMPLICIT", "CALLER", "TEST"}


def parse_rows():
    """解析迁移表的决策点行 → (周一, 周五, 翻转日) 元组列表（应为 11 行）。"""
    rows, inside = [], False
    for line in MIGRATION.splitlines():
        if line.startswith("─"):
            inside = not inside
            continue
        if not inside:
            continue
        parts = line.split()
        idx = next((i for i, p in enumerate(parts) if p in BEFORE_VALUES), None)
        if idx is None or len(parts) < idx + 3:
            continue  # 表头行与续行没有周一字段
        rows.append((parts[idx], parts[idx + 1], parts[idx + 2]))
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "migration-table.txt"), "w").write(MIGRATION)
    open(os.path.join(OUT, "week-ledger.txt"), "w").write(LEDGER)
    print(MIGRATION[:600])
    print("...\nweek-ledger.txt 已生成")
    # 自检：显式断言，不靠字符串计数碰运气
    rows = parse_rows()
    dated = [r for r in rows if r[2] != "—"]
    undated = [r for r in rows if r[2] == "—"]
    unclear = LEDGER.split("仍然讲不清楚的问题", 1)[1].split("下周唯一核心目标", 1)[0]
    checks = [
        ("迁移表 11 行决策点", len(rows) == 11),
        ("翻转判据：6 行带翻转日且周一≠周五、5 行无日且周一＝周五",
         len(dated) == 6 and all(b != a for b, a, _ in dated)
         and len(undated) == 5 and all(b == a for b, a, _ in undated)),
        ("翻转统计行口径 5＋1＋3＋2＝11", "＝ 11 决策点" in MIGRATION and "2 格不变" in MIGRATION),
        ("账本十问段标题齐全", all(q + "：" in LEDGER for q in TEN_QUESTIONS)),
        ("讲不清四条各配去向", unclear.count("去向：") == 4),
        ("标准回答在迁移表、账本引用指向它",
         "不只是把常量改成变量" in MIGRATION and "migration-table.txt" in LEDGER),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")


if __name__ == "__main__":
    main()
