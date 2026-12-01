#!/usr/bin/env python3
"""第 143 天核心模块：block_tile.py——块循环 Tiling 生成器（最小正向路径）。

把 D142 的蓝图变成生成器代码：gen_block_ir(g, tile)——
  外层 tile 壳（i0/j0/k0 步长=tile）
  ＋ 内层点循环（块内起点出发、全局边界结束——教学版简化；
    块内边界 min(i0+TM, M) 钳制是 D144 的 v2 设计）
  ＋ 今天的验证是形态级（管道全通＋phi 差异可 grep）；
    与朴素版的数值 bitwise 对照推迟到 D146 验收（S6 接入）
"""
from __future__ import annotations

import os
import subprocess

import graph_passes as gp
from loop_lower import run_s45, LowerError

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
LLVM = "/opt/homebrew/opt/llvm/bin"


def gen_block_ir(g: gp.Graph, tile=(2, 2, 3)) -> str:
    """生成块循环 IR（外层壳三层＋内层点循环三层——全局边界教学版）。"""
    main_op = None
    for n in g.nodes.values():
        if n.op in ("fused_matmul_bias_relu", "matmul"):
            main_op = n
    if main_op is None:
        raise LowerError("E202", "无 matmul 主算子")

    a_node = g.nodes[main_op.inputs[0]]
    b_node = g.nodes[main_op.inputs[1]]

    def shape_of(n):
        if n.op == "const":
            return tuple(n.attrs["shape"])
        if n.op == "reshape":
            return tuple(n.attrs["new_shape"])
        import re
        m = re.match(r"tensor<([\dx]+)xf32>", n.out_type)
        return tuple(int(x) for x in m.group(1).split("x"))

    M, K = shape_of(a_node)
    K2, N = shape_of(b_node)
    assert K == K2, f"K 不咬合 {K}≠{K2}"
    bias_node = g.nodes[main_op.inputs[2]] if len(main_op.inputs) > 2 else None
    has_bias = bias_node is not None
    apply_relu = main_op.op == "fused_matmul_bias_relu"

    TM, TN, TK = tile
    L = []
    L.append("// 块循环形态：外层 tile 壳＋内层点循环（D143 生成器）")
    L.append(f"// tile=({TM},{TN},{TK})，shape={M}x{K}x{N}")
    L.append("module {")
    L.append("  func.func @main_kernel(")
    L.append(f"      %a: memref<{M}x{K}xf32, strided<[{K}, 1]>>,")
    L.append(f"      %b: memref<{K}x{N}xf32, strided<[{N}, 1]>>")
    if has_bias:
        L.append(f"      , %bias: memref<{N}xf32, strided<[1]>>")
    L.append(f"    ) -> memref<{M}x{N}xf32> attributes {{ llvm.emit_c_interface }} {{")
    L.append(f"    %c = memref.alloc() : memref<{M}x{N}xf32>")
    L.append("    %c0 = arith.constant 0 : index")
    L.append("    %c1 = arith.constant 1 : index")
    L.append(f"    %cM = arith.constant {M} : index")
    L.append(f"    %cN = arith.constant {N} : index")
    L.append(f"    %cK = arith.constant {K} : index")
    L.append(f"    %cTM = arith.constant {TM} : index")
    L.append(f"    %cTN = arith.constant {TN} : index")
    L.append(f"    %cTK = arith.constant {TK} : index")
    if has_bias:
        L.append("    %z = arith.constant 0.0 : f32")
    else:
        L.append("    %z = arith.constant 0.0 : f32")
    # 外层 tile 壳
    L.append(f"    // 外层 tile 壳：步长 = tile")
    L.append("    scf.for %i0 = %c0 to %cM step %cTM {")
    L.append("      scf.for %j0 = %c0 to %cN step %cTN {")
    L.append("        scf.for %k0 = %c0 to %cK step %cTK {")
    # 内层点循环（全局边界——教学版简化：块与块重叠、每点被重复计算多次；
    # 重复写不保证同值（幂等前提未经检验）——数值正确性今天未验证，
    # bitwise 裁决留 D146 验收；块内边界 min(i0+TM, M) 是 D144 的 v2 设计）
    L.append("          // 内层点循环（块内起点→全局边界；教学版简化）")
    L.append("          scf.for %i = %i0 to %cM step %c1 {")
    L.append("            scf.for %j = %j0 to %cN step %c1 {")
    if has_bias:
        L.append(f"              %bj = memref.load %bias[%j] : memref<{N}xf32, strided<[1]>>")
        L.append("              %acc = scf.for %k = %k0 to %cK step %c1")
        L.append("                          iter_args(%acc = %bj) -> (f32) {")
    else:
        L.append("              %acc = scf.for %k = %k0 to %cK step %c1")
        L.append("                          iter_args(%acc = %z) -> (f32) {")
    L.append(f"                %aij = memref.load %a[%i, %k] : memref<{M}x{K}xf32, strided<[{K}, 1]>>")
    L.append(f"                %bkj = memref.load %b[%k, %j] : memref<{K}x{N}xf32, strided<[{N}, 1]>>")
    L.append("                %p = arith.mulf %aij, %bkj : f32")
    L.append("                %s = arith.addf %acc, %p : f32")
    L.append("                scf.yield %s : f32")
    L.append("              }")
    if apply_relu:
        L.append("              %pos = arith.constant 0.0 : f32")
        L.append("              %cond = arith.cmpf ogt, %acc, %pos : f32")
        L.append("              %r = arith.select %cond, %acc, %pos : f32")
        L.append(f"              memref.store %r, %c[%i, %j] : memref<{M}x{N}xf32>")
    else:
        L.append(f"              memref.store %acc, %c[%i, %j] : memref<{M}x{N}xf32>")
    L.append("            }")
    L.append("          }")
    L.append("        }")
    L.append("      }")
    L.append("    }")
    L.append(f"    func.return %c : memref<{M}x{N}xf32>")
    L.append("  }")
    L.append("}")
    return "\n".join(L)


def main():
    os.makedirs(OUT, exist_ok=True)
    g = gp.parse_graph(open("main.graph").read()) if os.path.exists("main.graph") else None
    if g is None:
        import shutil
        shutil.copy(os.path.join(HERE, "..", "..", "day-121", "code", "main.graph"), HERE)
        g = gp.parse_graph(open("main.graph").read())
    g2 = gp.run_s1(g)

    print("== ① 生成块循环 IR ==")
    ir = gen_block_ir(g2, tile=(2, 2, 3))
    open(os.path.join(OUT, "block-tiled.mlir"), "w").write(ir)
    n_lines = len(ir.splitlines())
    print(f"  {n_lines} 行（tile 壳三层＋点循环三层＋bias/relu）")

    print("\n== ② 七 pass 管道 ==")
    r = run_s45(ir, os.path.join(OUT, "tiled-run"), llvm_bin=LLVM)
    print(f"  ok={r['ok']}" + ("" if r["ok"] else f" ERROR: {r.get('error', '')[:100]}"))
    if not r["ok"]:
        return 1

    print("\n== ③ 与朴素版对照（产物差异可 grep）==")
    from e2e import gen_loop_ir_full
    plain_ir = gen_loop_ir_full(g2)
    r_plain = run_s45(plain_ir, os.path.join(OUT, "plain-run"), llvm_bin=LLVM)
    print(f"  朴素版 ok={r_plain['ok']}")
    t_tiled = open(r["ll"]).read()
    t_plain = open(r_plain["ll"]).read()
    # 差异证据：tile 版多三层壳循环（phi 更多）
    phi_t = t_tiled.count(" phi ")
    phi_p = t_plain.count(" phi ")
    print(f"  phi 计数：tile 版 {phi_t} vs 朴素版 {phi_p}（差 {phi_t-phi_p}——tile 壳的循环变量）")
    print(f"  → tile 参数真实生效（产物差异可 grep ✓）")

    print("\n== ④ 正确性：形态验证（数值 bitwise 留 D146）==\n")
    print("  （tile 版数值正确性今天未验证：全局边界下块重叠、每点被算多次、")
    print("  重复写不保证同值——完整对照在 S6 接入后做，D146 验收）")
    print("  形态对照：块循环六层（壳 i0/j0/k0＋点 i/j/k）与朴素版三层同过")
    print("  管道；迭代覆盖含重复计算（tile=(2,2,3) 时每点被算 2~8 次）")

    checks = [
        ("生成器产出 IR", n_lines > 40),
        ("七 pass 全通", r["ok"]),
        ("产物差异可 grep", phi_t > phi_p),
        ("tile 参数进 IR", "%cTM = arith.constant 2" in ir),
    ]
    for n, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {n}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
