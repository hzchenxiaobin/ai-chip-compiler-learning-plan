#!/usr/bin/env python3
"""第 156 天：整理关键 Pass——四份 Pass 文档（五要素＋前后 IR）。"""
from __future__ import annotations
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

DOCS = {
"shape-inference": """# Pass 文档：Shape 推导（S2 内嵌）

## 输入
  图 IR 的节点（const/arg/reshape）
## 输出
  每个 memref 的 (M, K, N) 尺寸
## 合法性
  三来源各管一段：const.shape 属性｜arg.tensor 类型正则｜reshape.new_shape
  推断不出 → E202 拒收（带节点 id）
## 收益
  shape 从图读出——不猜（D122 的设计决策）
## 限制
  只支持静态 shape；动态（?）走 D128 的描述符路径
## 前后 IR 示例
  前：reshape %x new_shape=[4,6] → 后：M=4, K=6（A 侧，S2 签名用）
  B 侧：const shape=[6,3]（原始 [3,6] 先经闸2 折成 [6,3]）→ K=6, N=3
  出处：D122 loop_lower._infer_shape／D143 shape_of
""",
"fusion": """# Pass 文档：融合（S1 闸4）

## 输入
  matmul→add(const bias)→relu 的单链（单使用者）
## 输出
  fused_matmul_bias_relu 单节点
## 合法性
  结构门：单使用者✓＋bias 是 const✓（多使用者/非 const 拒绝）
## 收益
  图 7→5 节点（少两个中间结果的存取）
  教学规模收益归零（cache 命中）——结构结论保持
## 限制
  输出多使用者不融（D83 T10）；bias 非常量不融
## 前后 IR 示例
  前：%7 = matmul %6, %1  %9 = add %7, %8  %10 = relu %9
  后：%10 = fused_matmul_bias_relu %6, %1, %8
  出处：D121 闸4 冻结产物（sw-no-fuse → sw-all-on，逐字）／语义蓝本 D83 T09
""",
"layout": """# Pass 文档：布局简化（S1 闸2）

## 输入
  transpose(const) 模式
## 输出
  编译期转置后的 const（值重排、类型更新）
## 合法性
  输入必须是 const（动态张量的 transpose 保留——运行时才知道数据）
## 收益
  权重搬进编译期——运行时零数据移动
## 限制
  只折 transpose(const)；transpose(动态) 保留
## 前后 IR 示例
  前：%4 = transpose %1 perm=[1, 0]（%1 是 const shape=[3,6]）
  后：%1 = const shape=[6,3] values=[转置后的值]（就地折叠——编号保持 %1）
  出处：D121 闸2 冻结产物（sw-no-layout → sw-all-on）／语义 D64/65
""",
"tiling": """# Pass 文档：Tiling（S2 块循环生成）

（阶段口径：minic 六阶段合同（D120/D122）把 Tiling 单列为 S3；
week-021 起的独立生成器把它并入 S2 循环生成——直接产出带块循环的
stage-2-loop.mlir——本文按后者口径）

## 输入
  朴素循环 IR＋tile (TM,TN,TK) 参数
## 输出
  块循环 IR（外层 tile 壳＋内层点循环）
## 合法性
  validate_tile：三元组＋整数＋≥1（5 负例拒收）
## 收益
  tile 参数真实生效（产物差异可 grep：tile 版 vs 朴素版 .ll 的
  phi 计数 7 vs 4——D146 acc-2x2x3 vs acc-plain；tile 参数之间的
  差异 grep stage-2-loop.mlir 的 %cTM 常量——多数非退化 tile 的
  phi 同为 7，phi 单独区分不了 tile 参数）
  性能：教学版 0.4×（D151 冻结 29.52→70.03ms——负优化的诚实记录）
## 限制
  教学版点循环用全局边界（幂等正确但重复计算——总计算量 ×3.24、
  每点 1~9 块（tile 64,64））；完整版（块内 min 钳制）是 future F-01 的后续
## 前后 IR 示例
  前：scf.for %i = %c0 to %cM step %c1
  后：scf.for %i0 = %c0 to %cM step %cTM { scf.for %i = %i0 to %cM step %c1 ...
  （引自 D151 e0-naive-O0／eB-tile64x64 冻结行——%cM=160、%cTM=64；
  %j0/%j 两层壳/点循环对称——此处省略）
  出处：D143~D146／D151（性能反例）
""",
}


ELEMS = ("## 输入", "## 输出", "## 合法性", "## 收益", "## 限制")


def main():
    os.makedirs(OUT, exist_ok=True)
    n = 0
    for name, doc in DOCS.items():
        open(os.path.join(OUT, f"pass-{name}.md"), "w").write(doc)
        n += 1
        # 五要素检查
        for elem in ELEMS:
            assert elem in doc, f"{name} 缺 {elem}"
    checks = [
        ("四份 Pass 文档", n == 4),
        ("五要素齐全", all(all(elem in d for elem in ELEMS) for d in DOCS.values())),
        ("前后 IR 示例", all("示例" in d for d in DOCS.values())),
        ("出处可追溯", all("出处" in d for d in DOCS.values())),
    ]
    for nm, okk in checks:
        print(f"  [{'PASS' if okk else 'FAIL'}] {nm}")
    return 0 if all(o for _, o in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
