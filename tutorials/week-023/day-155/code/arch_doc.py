#!/usr/bin/env python3
"""第 155 天：整理项目架构——架构图（职责与数据流）＋模块职责表。"""
from __future__ import annotations
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

ARCH = """minic 项目架构（职责与数据流版）

━━ 数据流（一条主链）━━

  mini 图 IR（.graph 文本）
      ↓ S1 图优化（五道闸：合法性→QDQ 清理→布局简化→reshape 合并→融合）
  优化后图（5 节点：arg+reshape+const×2+fused_matmul_bias_relu）
      ↓ S2 循环生成（shape 三来源推断＋tile 参数化块循环）
  循环 IR（scf.for 嵌套＋memref＋arith——D117 形态）
      ↓ S4 LLVM Lowering（八组 pass：canonicalize+cse→scf-to-cf→memref→func→cf→arith→index→reconcile）
  LLVM Dialect（纯 llvm.*——胶水 0）
      ↓ S5 代码生成（mlir-translate→.ll→llc/clang）
  机器码（.s→.o→lib.so——_mlir_ciface 四指针包装）
      ↓ S6 验证（AOT 执行＋k 序 golden bitwise）
  12/12 全对 ✓

  （编号说明：minic 管道编号 S0~S6——S0 读入并入图 IR 层、
    S3 Tiling 并入 S2（tile 记在 stage-2 步长），故 stage 文件从 1/2/4/5 起跳）

━━ 模块职责表 ━━

| 模块 | 职责 | 关键决策 | 出处 |
|---|---|---|---|
| graph_passes.py | S1 五道闸 | 破坏性从弱到强的顺序合同＋不动点 | D121 |
| e2e.py::gen_loop_ir_full | S2 朴素循环 | bias 融 k=0＋k 序累加 | D124 |
| constraints.py::gen_block_v2 | S2 块循环 | tile 参数化＋validate_tile 校验 | D143~46 |
| loop_lower.py::run_s45 | S4/S5 管道 | 每条 pass 单独跑（失败指认到条） | D122 |
| observability.py | 可观测层 | 四级 dump＋改写记录＋时间线 | D123 |
| minic.py | CLI 入口 | 四份合同（help/退出码/诊断/manifest） | D120 |
| specialize.py | 特化分发 | shape 查表两层分发（(shape,tile) 扩展·D144~45） | D129 |
| fallback.py | 回退链 | E301/302/303 四级降级 | D130 |
| allocator.py | 缓冲池 | 档位分桶＋99% 复用 | D131 |
| async_model.py | 异步仿真 | Stream/Event（CPU→GPU 映射） | D132 |

━━ 运行时层（S6 之后）━━

  调用方（driver/ctypes）→ BufferPool.acquire → Dispatcher.run
    → 命中特化？→ 是：特化 kernel（O2 展开）
    → miss（shape 未注册）：动态 kernel 兜底（正常分发路径，不触发 E302）
    → 特化执行异常：E302 记录＋动态重试（W301 性能降级警告）
  → RuntimeWithFallback 四级降级链 → 结果

━━ 关键接口（合同）━━

  · C 合同：_mlir_ciface sret 包装（D115 定→D116 手写→D117 真工具三次验证；
    D122 扩 bias 四参 (out,a,b,bias)·D124 验证）——描述符 rank2 56B／rank1（bias）40B
  · manifest 合同：version/input/tile/stages/exit_code
  · 诊断合同：E1xx 用法/E2xx 编译/E3xx 运行时/W1xx 警告
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "architecture.txt"), "w").write(ARCH)
    checks = [
        ("数据流六层", "S1" in ARCH and "S6" in ARCH),
        ("职责表 ≥10 模块", ARCH.count("\n| ") - 1 >= 10),
        ("运行时层在档", "Dispatcher" in ARCH),
        ("三份合同", "C 合同" in ARCH and "manifest" in ARCH),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
