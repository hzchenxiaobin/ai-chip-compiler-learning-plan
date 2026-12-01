# Pass 文档：Tiling（S2 块循环生成）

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
