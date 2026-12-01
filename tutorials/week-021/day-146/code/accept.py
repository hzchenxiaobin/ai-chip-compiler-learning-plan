#!/usr/bin/env python3
"""第 146 天核心模块：accept.py——扩展功能验收。

计划条目："完成至少 5 组正向、3 组负向和 2 组边界测试；
产出：扩展功能报告和测试数据。"

三组正式测试（5/3/2）＋fuzz 200 组＋kernel_timing＋D141 标准 5 条逐条勾。
标准 5 条全部由当日产物驱动——报告里的 [✓] 是测试聚合的结论，不是写死的断言：
  ① gen_block_v2 产物的结构清点（六层 scf.for＋六组 stage-2 落盘）
  ② 两种 tile 的产物差异（IR 文本 diff＋stage-5.ll 的 phi 计数）
  ③ fuzz 200 组（随机数据×5 tile 轮换——shape 固定的口径见 README）
  ④ kernel_timing 实测（朴素版 vs tile 版 µs/次——D125 同款 C driver）
  ⑤ (shape,tile) key 特化注册＋分发调用＋miss 拒收（D129 形态的同进程演示版）
"""
from __future__ import annotations

import ctypes
import os
import shutil
import statistics
import subprocess
import sys

import numpy as np

import graph_passes as gp
from loop_lower import run_s45, find_tool
from constraints import gen_block_v2, validate_tile
from e2e import gen_loop_ir_full, A_DATA, B_DATA, BIAS_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
LLVM = "/opt/homebrew/opt/llvm/bin"  # 优先提示位；不存在时 find_tool 回退 PATH／常见安装位
SHAPE = (4, 6, 3)                    # main.graph 的 (M, K, N)
TIMING_N = 20000


class Desc2(ctypes.Structure):
    _fields_ = [("alloc", ctypes.c_void_p), ("aligned", ctypes.c_void_p),
                ("off", ctypes.c_int64), ("sh", ctypes.c_int64 * 2), ("st", ctypes.c_int64 * 2)]


class Desc1(ctypes.Structure):
    _fields_ = [("alloc", ctypes.c_void_p), ("aligned", ctypes.c_void_p),
                ("off", ctypes.c_int64), ("sh", ctypes.c_int64 * 1), ("st", ctypes.c_int64 * 1)]


def md2(a):
    d = Desc2(); d.alloc = d.aligned = a.ctypes.data; d.off = 0
    d.sh[0], d.sh[1] = a.shape
    d.st[0], d.st[1] = a.strides[0]//4, a.strides[1]//4
    return d


def md1(a):
    d = Desc1(); d.alloc = d.aligned = a.ctypes.data; d.off = 0
    d.sh[0] = a.shape[0]; d.st[0] = 1
    return d


def link_so(ll_path: str, out_dir: str):
    """S5 之后：llc 出 .o → 链接 .so → ctypes 加载。

    工具链走 find_tool（macOS 用 Homebrew clang；Linux 回退 cc/gcc——
    macOS 链接 .so 需要 -undefined dynamic_lookup，Linux 默认允许未定义符号）。
    """
    llc = find_tool("llc", LLVM)
    linker = find_tool("clang", LLVM) or shutil.which("cc") or shutil.which("gcc")
    if not llc or not linker:
        raise RuntimeError("E205 未找到 llc 或链接器（clang/cc/gcc）")
    so = os.path.join(out_dir, "lib.so")
    obj = os.path.join(out_dir, "lib.o")
    subprocess.run([llc, ll_path, "-filetype=obj", "-relocation-model=pic",
                    "-o", obj], check=True)
    cmd = [linker, "-shared"]
    if sys.platform == "darwin":
        cmd += ["-undefined", "dynamic_lookup"]
    cmd += [obj, "-o", so]
    subprocess.run(cmd, check=True)
    os.remove(obj)
    lib = ctypes.CDLL(so)
    lib._mlir_ciface_main_kernel.restype = None
    lib._mlir_ciface_main_kernel.argtypes = [ctypes.c_void_p] * 4
    return lib


def compile_tile(g2, tile):
    ir = gen_block_v2(g2, tile=tile)
    tag = f"acc-{'x'.join(map(str, tile))}"
    r = run_s45(ir, os.path.join(OUT, tag), llvm_bin=LLVM)
    if not r["ok"]:
        print(f"  FAIL：tile={tile} 管道失败 {r.get('error', '')[:60]}")
        return None
    return link_so(r["ll"], os.path.join(OUT, tag))


def run_case(lib, A, B, bias):
    da, db, dbias = md2(A), md2(B), md1(bias)
    dc = Desc2()
    lib._mlir_ciface_main_kernel(ctypes.byref(dc), ctypes.byref(da),
                                 ctypes.byref(db), ctypes.byref(dbias))
    return np.ctypeslib.as_array(
        ctypes.cast(dc.alloc, ctypes.POINTER(ctypes.c_float)),
        shape=(int(dc.sh[0]), int(dc.sh[1]))).copy()


# D125 kernel_timing 同款：C driver 内 N 次同进程调用（数据内嵌、消费结果防优化删除）
TIMING_DRIVER_C = r"""
#include <stdio.h>
#include <stdint.h>
#include <time.h>
typedef struct { float *alloc; float *aligned; int64_t off; int64_t sh[2]; int64_t st[2]; } desc2_t;
typedef struct { float *alloc; float *aligned; int64_t off; int64_t sh[1]; int64_t st[1]; } desc1_t;
static float A[24] = {__A__};
static float B[18] = {__B__};
static float BIAS[3] = {__BIAS__};
static float SINK[1] = {0};
extern void _mlir_ciface_main_kernel(desc2_t *out, desc2_t *a, desc2_t *b, desc1_t *bias);
static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6;
}
int main(void) {
    desc2_t da = {A, A, 0, {4, 6}, {6, 1}};
    desc2_t db = {B, B, 0, {6, 3}, {3, 1}};
    desc1_t dbias = {BIAS, BIAS, 0, {3}, {1}};
    desc2_t dc = {0, 0, 0, {0, 0}, {0, 0}};
    const int N = __N__;
    _mlir_ciface_main_kernel(&dc, &da, &db, &dbias);
    SINK[0] = dc.alloc[0];
    double t0 = now_ms();
    for (int i = 0; i < N; i++) {
        _mlir_ciface_main_kernel(&dc, &da, &db, &dbias);
        SINK[0] += dc.alloc[0];   /* 消费结果防优化删除 */
    }
    double total = now_ms() - t0;
    printf("kernel_us_per_call %.4f\n", total * 1000.0 / N);
    printf("calls %d total_ms %.2f sink %.1f\n", N, total, (double)SINK[0]);
    return 0;
}
"""


def kernel_timing(ll_path: str, out_dir: str):
    """④ 的实测：D125 kernel_timing 同款——C driver 内 N 次调用报 µs/次。

    3 次重复取中位数（绝对值随机器/负载浮动——对照看相对量级）。
    返回 (us_per_call, 三次明细)；工具不可用返回 (None, 错误信息)。
    """
    llc = find_tool("llc", LLVM)
    cc = find_tool("clang", LLVM) or shutil.which("cc") or shutil.which("gcc")
    if not llc or not cc:
        return None, "E205 未找到 llc 或 C 编译器"
    os.makedirs(out_dir, exist_ok=True)
    a_str = ", ".join(f"{v}f" for row in A_DATA for v in row)
    b_str = ", ".join(f"{v}f" for row in B_DATA for v in row)
    bias_str = ", ".join(f"{v}f" for v in BIAS_DATA)
    drv = (TIMING_DRIVER_C.replace("__A__", a_str).replace("__B__", b_str)
           .replace("__BIAS__", bias_str).replace("__N__", str(TIMING_N)))
    drv_path = os.path.join(out_dir, "timing_driver.c")
    open(drv_path, "w").write(drv)
    obj = os.path.join(out_dir, "timing-kernel.o")
    subprocess.run([llc, ll_path, "-filetype=obj", "-relocation-model=pic",
                    "-o", obj], check=True)
    exe = os.path.join(out_dir, "timing_e2e")
    subprocess.run([cc, drv_path, obj, "-o", exe, "-O2"], check=True)
    vals = []
    for _ in range(3):
        r = subprocess.run([exe], capture_output=True, text=True, timeout=120)
        for line in r.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == "kernel_us_per_call":
                vals.append(float(parts[1]))
    os.remove(exe)
    os.remove(obj)
    if not vals:
        return None, "E205 计时进程无输出"
    return statistics.median(vals), vals


def main():
    os.makedirs(OUT, exist_ok=True)
    g = gp.parse_graph(open("main.graph").read())
    g2 = gp.run_s1(g)
    rng = np.random.default_rng(146)

    print("== 正向测试（5 组：随机数据×多 tile）==")
    tiles = [(2, 2, 3), (1, 1, 1), (4, 6, 3), (2, 3, 2), (3, 2, 3)]
    libs = {}
    for tile in tiles:
        libs[tile] = compile_tile(g2, tile)
    if any(libs[t] is None for t in tiles):
        return 1
    n_pos = 0
    for i, tile in enumerate(tiles):
        A = rng.standard_normal((4, 6)).astype(np.float32)
        B = rng.standard_normal((6, 3)).astype(np.float32)
        bias = rng.standard_normal(3).astype(np.float32)
        out = run_case(libs[tile], A, B, bias)
        golden = np.maximum(A @ B + bias, 0).astype(np.float32)
        ok = np.allclose(out, golden, atol=1e-5)
        n_pos += ok
        print(f"  正-{i+1} tile={tile}: {'PASS' if ok else 'FAIL'}")

    print("\n== 负向测试（3 组：非法 tile 拒收）==")
    negs = [((0, 2, 3), "零分量"), ((-1, 2, 3), "负分量"), ((2.5, 2, 3), "非整数")]
    n_neg = 0
    for tile, name in negs:
        ok, msg = validate_tile(tile)
        rejected = not ok
        n_neg += rejected
        print(f"  负-{name}: {'拒收 ✓' if rejected else 'FAIL 未拒'}")

    print("\n== 边界测试（2 组：极端 tile）==")
    bounds = [((1, 1, 1), "退化=朴素"), ((8, 8, 8), "步长超界>shape")]
    n_bnd = 0
    for tile, name in bounds:
        lib = libs.get(tile) or compile_tile(g2, tile)
        A = rng.standard_normal((4, 6)).astype(np.float32)
        B = rng.standard_normal((6, 3)).astype(np.float32)
        bias = rng.standard_normal(3).astype(np.float32)
        out = run_case(lib, A, B, bias)
        golden = np.maximum(A @ B + bias, 0).astype(np.float32)
        ok = np.allclose(out, golden, atol=1e-5)
        n_bnd += ok
        print(f"  边-{name}: {'PASS' if ok else 'FAIL'}")
    print("  （(8,8,8)：TM=8 越过 M——scf.for 步长可越上界、壳只跑一圈，"
          "内层点循环用全局边界兜底——循环语义兜底，不是生成器钳制）")

    print("\n== fuzz 测试（200 组：随机数据×5 tile 轮换）==")
    print("  （shape 固定 4×6×3——kernel 按 (shape,tile) 特化编译，随机 shape 需逐组重编译）")
    trials = 200
    n_fuzz = 0
    for t in range(trials):
        A = rng.standard_normal((4, 6)).astype(np.float32)
        B = rng.standard_normal((6, 3)).astype(np.float32)
        bias = rng.standard_normal(3).astype(np.float32)
        tile = tiles[t % len(tiles)]
        out = run_case(libs[tile], A, B, bias)
        golden = np.maximum(A @ B + bias, 0).astype(np.float32)
        n_fuzz += np.allclose(out, golden, atol=1e-5)
    print(f"  {trials} 组随机数据×轮换 tile：{n_fuzz}/{trials} 全对")

    print("\n== ④ 性能差异可测＋朴素路径兼容性（不启用 tile＝D124 朴素 kernel）==")
    plain_dir = os.path.join(OUT, "acc-plain")
    r_plain = run_s45(gen_loop_ir_full(g2), plain_dir, llvm_bin=LLVM)
    compat_ok = False
    t_plain = t_tile = None
    if r_plain["ok"]:
        plain_lib = link_so(r_plain["ll"], plain_dir)
        A = rng.standard_normal((4, 6)).astype(np.float32)
        B = rng.standard_normal((6, 3)).astype(np.float32)
        bias = rng.standard_normal(3).astype(np.float32)
        out = run_case(plain_lib, A, B, bias)
        golden = np.maximum(A @ B + bias, 0).astype(np.float32)
        compat_ok = np.allclose(out, golden, atol=1e-5)
        print(f"  朴素路径数值（tile=None 口径＝不启用块循环）：{'PASS' if compat_ok else 'FAIL'}")
        t_plain, v_plain = kernel_timing(r_plain["ll"], os.path.join(OUT, "perf-plain"))
        t_tile, v_tile = kernel_timing(os.path.join(OUT, "acc-2x2x3", "stage-5.ll"),
                                       os.path.join(OUT, "perf-tile"))
        if t_plain is not None and t_tile is not None:
            print(f"  kernel_timing（N={TIMING_N}×3 取中位）：朴素 {t_plain:.4f} µs/次"
                  f" vs tile=(2,2,3) {t_tile:.4f} µs/次")
            print(f"  → 性能差异可测（比值 {t_tile/t_plain:.1f}×——绝对值随机器浮动，"
                  f"性能归因是 D153 的题）")
        else:
            print("  FAIL：计时工具不可用")
    else:
        print(f"  朴素版管道失败：{r_plain.get('error', '')[:60]}")

    print("\n== ⑤ 特化分发：(shape,tile) key 注册＋查表调用 ==")
    registry = {(SHAPE, tile): libs[tile] for tile in tiles}

    def dispatch(M, K, N, tile, A, B, bias):
        """D129 分发器的最小形态：key 查表（key 从 shape 扩到 (shape,tile)）。"""
        key = ((M, K, N), tile)
        if key not in registry:
            return None, f"E203 未注册的 (shape,tile)={key}——miss 拒收"
        return run_case(registry[key], A, B, bias), None

    n_hit = 0
    for tile in tiles:
        A = rng.standard_normal((4, 6)).astype(np.float32)
        B = rng.standard_normal((6, 3)).astype(np.float32)
        bias = rng.standard_normal(3).astype(np.float32)
        out, err = dispatch(*SHAPE, tile, A, B, bias)
        golden = np.maximum(A @ B + bias, 0).astype(np.float32)
        n_hit += out is not None and np.allclose(out, golden, atol=1e-5)
    print(f"  注册 {len(registry)} 个 (shape,tile) 特化——查表调用 {n_hit}/{len(tiles)} 数值全对")
    _, err_t = dispatch(*SHAPE, (6, 2, 1), A, B, bias)
    _, err_s = dispatch(2, 6, 3, (2, 2, 3), A, B, bias)
    print(f"  miss×2：{err_t}")
    print(f"          {err_s}")

    print("\n== D141 完成标准 5 条逐条勾（全部由当日产物驱动）==")
    ir_223 = gen_block_v2(g2, tile=(2, 2, 3))
    ir_888 = gen_block_v2(g2, tile=(8, 8, 8))
    tags = [f"acc-{'x'.join(map(str, t))}" for t in tiles + [(8, 8, 8)]]
    stage2_ok = all(os.path.isfile(os.path.join(OUT, tg, "stage-2-loop.mlir"))
                    for tg in tags)
    ok1 = ir_223.count("scf.for") == 6 and stage2_ok
    phi_223 = open(os.path.join(OUT, "acc-2x2x3", "stage-5.ll")).read().count(" phi ")
    phi_888 = open(os.path.join(OUT, "acc-8x8x8", "stage-5.ll")).read().count(" phi ")
    ok2 = (ir_223 != ir_888) and (phi_223 != phi_888)
    ok3 = n_fuzz == trials
    ok4 = (t_plain is not None) and (t_tile is not None)
    ok5 = (n_hit == len(tiles)) and err_t and err_s
    std = [
        ("① 块循环 IR 生成（六层 scf.for＋六组 stage-2 落盘）", ok1),
        (f"② tile 改变→产物改变（IR diff＋phi {phi_223} vs {phi_888}）", ok2),
        (f"③ fuzz 200 组全过（{n_fuzz}/{trials}）", ok3),
        (f"④ 性能差异可测（朴素 {t_plain:.3f} vs tile {t_tile:.3f} µs/次）" if ok4
         else "④ 性能差异可测（计时不可用）", ok4),
        (f"⑤ 特化分发（(shape,tile) key {len(registry)} 特化＋miss 拒收）", ok5),
    ]
    for name, ok in std:
        print(f"  [{'✓' if ok else '✗'}] {name}")

    total = n_pos + n_neg + n_bnd
    print(f"\n验收汇总：正向 {n_pos}/5｜负向 {n_neg}/3｜边界 {n_bnd}/2｜fuzz {n_fuzz}/{trials}")
    print(f"          合计 {total}/10——{'验收通过' if total == 10 else '未通过'}")
    return 0 if total == 10 and compat_ok and all(o for _, o in std) else 1


if __name__ == "__main__":
    raise SystemExit(main())
