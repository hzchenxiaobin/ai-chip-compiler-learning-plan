#!/usr/bin/env python3
"""第 157 天：Lowering 文档——MatMul 串联各阶段 IR＋关键转换标注。"""
from __future__ import annotations
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

DOC = """# Lowering 文档：一个 MatMul 的六阶段旅程

主线：抽象逐级消失、语义全程保持。
示例：main.graph（11 节点）→ 执行（12/12 bitwise）
证据出处：main.graph（D124 输入）→ D121 stage-1-graph-opt.graph（S1 融合后）→
D124 outputs/e2e-run 的 stage-2~stage-5 产物（下文快照行均可在其中 grep）

## 阶段 1：图 IR（抽象最高）
  `%10 = relu(%9 = add(%7 = matmul(%6, %4), %8))`
  · 算子语义在场：「这是融合过的 MatMul+Bias+Relu」
  · 关键转换（→阶段 2）：S1 融合——三个节点变一个 fused_matmul_bias_relu

## 阶段 2：循环 IR（scf.for＋memref）
  `scf.for %k ... iter_args(%acc = %bj)` + `memref.load/store`
  · bias 融在 k=0 圈（iter_args 初值）；k 序乘加链；cmpf+select（relu）
  · 关键转换（→阶段 3）：convert-scf-to-cf——结构化的 for 拆成
    init/header/body/latch 四块（块参数出现——phi 的前身）

## 阶段 3：cf 层（块＋跳转）
  `cf.br ^bb5(%c0, %4 : index, f32)` / `cf.cond_br %7, ^bb6, ^bb7`
  · 「这是循环」的结构语义消失——只剩块与跳转边（%4＝bias，k=0 初值随边走）
  · 关键转换（→阶段 4）：五个 convert——memref→描述符、func→llvm.func、
    cf→llvm.br、arith→llvm 指令、index→i64

## 阶段 4：LLVM Dialect（纯 llvm.*）
  `llvm.extractvalue`×N＋`llvm.getelementptr`＋`llvm.load/fmul/fadd`
  · memref 类型消失——5 字段描述符（56B）；胶水由 reconcile 清零
  · 关键转换（→阶段 5）：mlir-translate——R1 重编号/R2 常量内联/R3 块参数→phi

## 阶段 5：LLVM IR（.ll）
  `%49 = icmp slt i64 %48, 4` + `%57 = load float, ptr %56, align 4`
  · MLIR 的名字消失（%cM→%26）；常量内联进指令（4＝M）；块参数变 phi
  · `_mlir_ciface_main_kernel(ptr, ptr, ptr, ptr)`——C 合同在此定形
  · 关键转换（→阶段 6）：llc/clang 指令选择＋寄存器分配

## 阶段 6：机器码（.s）
  `ldr s1, [x20, x12, lsl #2]` / `fmul s2, s2, s3`（arm64 汇编）
  · SSA 消失（寄存器复用）；类型消失（只有位宽）；malloc→bl 调用
  · 执行：C 驱动（verify_driver.c）按 C 合同调用——12/12 bitwise ✓

## 信息守恒（D119 的结论在新证据下的复述）
  每层「保留什么」与「丢失什么」：
  · 算子语义：阶段 2 消失（三层 for 不再「是」MatMul）
  · shape 决策：阶段 5 内联成常量（icmp slt ..., 4 的 4=M）
  · 描述符合同：阶段 4 新增（D115 的 56B 契约）
  · 正确性裁判：阶段 6 的执行＋golden——每层的语义保持由它总验
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "lowering-doc.md"), "w").write(DOC)
    stages = DOC.count("## 阶段")
    checks = [
        ("六阶段齐全", stages == 6),
        ("关键转换标注", DOC.count("关键转换") == 5),
        ("信息守恒段", "信息守恒" in DOC),
        ("C 合同在档", "_mlir_ciface" in DOC),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
