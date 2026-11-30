#!/usr/bin/env bash
# run_all.sh —— 第 57 天一键复跑：Python 布局实验 + MLIR memref 视图实验。
#
# 用法：bash run_all.sh
# 输出：屏幕打印全部结果，并把真实输出保存到 outputs/ 目录。
# 说明：开 pipefail，让「命令 | tee」报告命令本身（而非 tee）的退出码；
#       任一步失败，脚本以非零码收尾；没装 mlir-opt 时直接跳过 MLIR
#       三个步骤（不动 outputs/ 里已保存的文件，而不是用空输出覆盖它们）。

set -u
set -o pipefail
cd "$(dirname "$0")"
OUT=outputs
mkdir -p "$OUT"

MLIR_OPT="${MLIR_OPT:-mlir-opt}"
if ! command -v "$MLIR_OPT" >/dev/null 2>&1; then
  if [ -x /usr/lib/llvm-18/bin/mlir-opt ]; then
    MLIR_OPT=/usr/lib/llvm-18/bin/mlir-opt
  fi
fi

HAS_MLIR=1
command -v "$MLIR_OPT" >/dev/null 2>&1 || HAS_MLIR=0

FAILED=0

echo "== 环境 =="
uname -sm
python3 --version
if [ "$HAS_MLIR" -eq 1 ]; then
  "$MLIR_OPT" --version | head -1
else
  echo "mlir-opt: 未找到，跳过步骤 3–5（MLIR 对照实验）"
fi
python3 -c "import numpy; print('numpy', numpy.__version__)"
echo

echo "== 1. layout_lab.py（同一存储的三个视图 + reshape 对照）=="
python3 layout_lab.py | tee "$OUT/layout_lab.txt"
rc=$?
echo "exit=$rc"
[ "$rc" -ne 0 ] && FAILED=1
echo

echo "== 2. test_layout.py（验收测试）=="
python3 test_layout.py | tee "$OUT/test_layout.txt"
rc=$?
echo "exit=$rc"
[ "$rc" -ne 0 ] && FAILED=1
echo

if [ "$HAS_MLIR" -eq 1 ]; then
  echo "== 3. layout_views.mlir：解析 + 验证 + 打印 =="
  "$MLIR_OPT" layout_views.mlir | tee "$OUT/layout_views_roundtrip.mlir"
  rc=$?
  echo "exit=$rc"
  [ "$rc" -ne 0 ] && FAILED=1
  echo

  echo "== 4. layout_views.mlir --canonicalize：元数据折叠成常数 =="
  "$MLIR_OPT" --canonicalize layout_views.mlir | tee "$OUT/layout_views_canon.mlir"
  rc=$?
  echo "exit=$rc"
  [ "$rc" -ne 0 ] && FAILED=1
  echo

  echo "== 5. bad_load.mlir：Verifier 应拒绝（退出码 1）=="
  if "$MLIR_OPT" bad_load.mlir > "$OUT/bad_load.txt" 2>&1; then
    echo "意外通过：Verifier 未拦截错误下标"
    exit 1
  else
    rc=$?
    if [ "$rc" -eq 127 ]; then
      echo "mlir-opt 启动失败（exit=127 是「命令找不到/无法执行」，不是 Verifier 拒绝）"
      exit 127
    fi
    echo "Verifier 按预期拒绝（exit=$rc），诊断如下："
    cat "$OUT/bad_load.txt"
  fi
  echo
else
  echo "== 3–5. 跳过 MLIR 实验（无 mlir-opt；outputs/ 中已保存的输出原样保留）=="
  echo
fi

if [ "$FAILED" -ne 0 ]; then
  echo "run_all: 有步骤失败（看上方各步 exit 码），本次 outputs/ 里写回的不是全部通过的结果"
  exit 1
fi
echo "run_all: 全部完成"
