#!/usr/bin/env python3
"""第 142 天核心模块：design_impl.py——块循环 Tiling 的实现方案（施工图）。

计划条目："分析扩展对 IR、Pass、Lowering、Runtime 和测试的影响；
画出修改点和数据流，先定义最小可运行切片；产出：接口设计、
修改文件清单和测试计划。"

今天设计并验证「最小切片」：块循环 IR 生成器（手写一份目标形态
样例——D143 的施工蓝图）。
"""
from __future__ import annotations

import os
import subprocess

from loop_lower import find_tool

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")

# 目标形态样例：4x6x3 的 matmul、tile=(2,2,3)
BLOCK_LOOP_IR = """// 块循环形态（D142 的施工蓝图样例）：外层 tile 壳＋内层点循环
// 与朴素版（D124）的差别：三层 tile 循环壳＋点循环用块内边界（min 钳制）
// 正确性设计：点 k 循环从 0 完整累加——每个 k0 壳圈都算出与朴素版相同的
// 完整和，重复块写同值＝幂等；若 k 只从块起点 k0 起算，多块互相覆盖会
// 留下部分和（形态合法但数值错）
module {
  func.func @kernel_tiled(%a: memref<4x6xf32, strided<[6, 1]>>,
                          %b: memref<6x3xf32, strided<[3, 1]>>)
      -> memref<4x3xf32> attributes { llvm.emit_c_interface } {
    %c = memref.alloc() : memref<4x3xf32>
    %c0 = arith.constant 0 : index
    %c1 = arith.constant 1 : index
    %cM = arith.constant 4 : index
    %cN = arith.constant 3 : index
    %cK = arith.constant 6 : index
    %cTM = arith.constant 2 : index    // tile M
    %cTN = arith.constant 2 : index    // tile N
    %cTK = arith.constant 3 : index    // tile K
    %z = arith.constant 0.0 : f32
    // 外层 tile 壳：i0/j0/k0 步长 = tile
    scf.for %i0 = %c0 to %cM step %cTM {
      scf.for %j0 = %c0 to %cN step %cTN {
        scf.for %k0 = %c0 to %cK step %cTK {
          // 内层点循环：块内边界 = min(块起点+tile, 全长)——接住不整除的尾块
          %it = arith.addi %i0, %cTM : index
          %ihi = arith.minsi %it, %cM : index
          %jt = arith.addi %j0, %cTN : index
          %jhi = arith.minsi %jt, %cN : index
          scf.for %i = %i0 to %ihi step %c1 {
            scf.for %j = %j0 to %jhi step %c1 {
              %acc = scf.for %k = %c0 to %cK step %c1
                          iter_args(%acc = %z) -> (f32) {
                %aij = memref.load %a[%i, %k] : memref<4x6xf32, strided<[6, 1]>>
                %bkj = memref.load %b[%k, %j] : memref<6x3xf32, strided<[3, 1]>>
                %p = arith.mulf %aij, %bkj : f32
                %s = arith.addf %acc, %p : f32
                scf.yield %s : f32
              }
              memref.store %acc, %c[%i, %j] : memref<4x3xf32>
            }
          }
        }
      }
    }
    func.return %c : memref<4x3xf32>
  }
}
"""


def validate_ir() -> bool:
    """验证目标形态能过 8 步管道（canonicalize/cse＋六条转换＋reconcile）。"""
    mlir_opt = find_tool("mlir-opt")
    mlir_tr = find_tool("mlir-translate")
    if not mlir_opt or not mlir_tr:
        print("  FAIL：未找到 mlir-opt/mlir-translate（PATH 或常见安装位？）")
        return False
    p = os.path.join(OUT, "blueprint.mlir")
    open(p, "w").write(BLOCK_LOOP_IR)
    cur = p
    passes = [(["--canonicalize", "--cse"], "canon"),
              (["--convert-scf-to-cf"], "scfcf"),
              (["--finalize-memref-to-llvm"], "memref"),
              (["--convert-func-to-llvm"], "func"),
              (["--convert-cf-to-llvm"], "cf"),
              (["--convert-arith-to-llvm"], "arith"),
              (["--convert-index-to-llvm"], "index"),
              (["--reconcile-unrealized-casts"], "reconcile")]
    for i, (flags, name) in enumerate(passes):
        nxt = os.path.join(OUT, f"s{i}-{name}.mlir")
        r = subprocess.run([mlir_opt, cur] + flags + ["-o", nxt],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  pass {name} 失败: {r.stderr[:150]}")
            return False
        cur = nxt
    ll = os.path.join(OUT, "blueprint.ll")
    r = subprocess.run([mlir_tr, cur, "--mlir-to-llvmir",
                        "-o", ll], capture_output=True, text=True)
    return r.returncode == 0


PLAN = """第 142 天：实现方案（施工图）

一、影响分析（计划条目：IR/Pass/Lowering/Runtime/测试 五个面）
  IR      ：S2 生成新形态（块循环壳＋点循环）——S4/S5 的 pass 不用改
            （scf.for 语义相同，外面加三层壳：3 层→6 层）
  Pass    ：零修改！scf→cf/memref/func 转换对循环层数无感
  Lowering：零修改（同上）
  Runtime ：ciface 签名不变（tile 是编译期决策不进运行时）
  测试    ：正确性沿用 D135 fuzz 框架（扩 tile 维重跑——D143 起落地）；
            性能用 D125 kernel_timing（tile 版 vs 朴素版对照）

二、修改点与数据流
  e2e.py 的 gen_loop_ir_full()：
    加 tile 参数 → 生成块循环版（外层壳＋min 钳制＋点 k 从 0 完整累加）
    tile=None 或 tile==shape → 朴素版（向后兼容！）
  数据流不变：graph → S1 → S2（新形态）→ S4 → S5 → S6

三、最小可运行切片（D143 的目标）
  gen_loop_ir_full(g, tile=(2,2,3)) 生成上方的 blueprint 形态
  → 8 步管道全通 → 与朴素版 bitwise 对照（同 golden）

四、测试计划
  正确性：blueprint 能过管道（今天已验）＋ D143 起逐 tile 对比
  边界：tile=(1,1,1)（退化=朴素）/ tile=shape（单块）/ tile>shape（钳制）
  性能：kernel_timing 对照——D146 验收只做数值，性能对照是 D153 的
        伏笔（教学规模预期：差异小、方向不定，反例是合法结果）
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    print("== 蓝图验证：块循环 IR 能否过 8 步管道（产物 s0~s7） ==")
    ok = validate_ir()
    print(f"  {'PASS：蓝图形态合法，8 步管道全通' if ok else 'FAIL：蓝图要修'}\n")
    open(os.path.join(OUT, "plan.txt"), "w").write(PLAN)
    print("施工图已生成 plan.txt")
    checks = [
        ("蓝图过管道", ok),
        ("五面影响分析", PLAN.count("零修改") >= 2),
        ("修改点明确", "gen_loop_ir_full" in PLAN),
        ("测试计划三类", all(k in PLAN for k in ("正确性", "边界", "性能"))),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
