# 第 124 天：端到端 MatMul＋Bias＋Relu——首个完整项目可运行版本：12/12 bitwise

> **今日目标**：完成本教程后，你能做到五件事——跑通**首个完整端到端管道**：一条链 `11 节点图 IR → S1 融合（matmul+bias+relu→fused）→ S2 点循环真实展开（34 行 MLIR：三重 scf.for＋load/mulf/addf/store 逐点写全）→ S4 八组 pass（胶水 0）→ S5 .ll/.s → S6 AOT 执行（clang 编译内嵌 golden 的 C driver）`，最终 **12/12 点与 numpy 参考逐位一致**（C[0]=22.125、C[1]=24.25——手算锚点 `relu(-0.25 + 0.5×2−1×5+2×8+0+1.5×14−0.5×17)` 可笔算验证）；讲清计划条目"**融合算子如何映射到实际循环**"的具体答案（fused_matmul_bias_relu = 三重 scf.for＋**bias 进 iter_args 初值**（k=0 圈语义）＋k 序乘加链＋**cmpf ogt＋select** 收尾——融合没有魔法，只是把三个节点的语义写进一个循环体）；避开两个深坑——**golden 的差值诊断与口径**（第一版 golden 算出 C[1]=24.625、kernel 输出 24.25，差 0.375——复盘用量级分析排除"序差"：本例手算友好数据在 f32 里全精确、任何求和序同值，真序差只有 ±1~2 ULP 量级；数值指纹 24.625＝`A@B[0,1]+bias[0]`、0.375＝bias[0]−bias[1] 指向 bias 索引错位。bitwise 判据确实要求 golden 与 kernel 同序——k 序手写（bias 先进 acc 逐次 addf）防的是随机数据下的序差，D78~D80 的浮点课在 S6 落地）与 **-O0 的连锁反应**（实测：-O0 关掉 QDQ 清理 → quantize 残留 → S2 支持集不含 quantize → E202 拒收——**有的优化开关不只是性能选项，是后续阶段能否工作的前提**，D121"清理创造机会"的端到端版）；独立运行 `./run_all.sh` 复现 **11 项测试**（TP1 端到端全链路、TP2 融合语义——relu 活到 .ll、TP3 bias 融 k=0、TP4 golden 口径、TP5 C 合同四指针、TP6 -O0 连锁、TP7 前四天合同回归）；说清"**首个完整项目可运行版本**"的准确含义（不是每层都用最重的实现，而是每层都有真实实现、层层咬合、端到端可验证）。
> **预计时间**：学习 35 分钟＋实践 55 分钟
> **前置准备**：本周前四天的全部零件——D121 的 S1（融合决策）、D122 的 S2~S5 管道与失败诊断、D123 的可观测层、D120 的合同框架；以及 D118 的四条执行路线（今天 S6 用 AOT 路线 1 的自动化版）、D85~D90 的任务单（iter_args 累加器初值机制的出处——今天把初值从 0.0 换成 bias[j]，bias 进初值的融合语义来自 D121 的融合合同）、D78~D80 的浮点课（golden 口径与序差量级的理论基础）。工具：python3＋numpy＋本机 LLVM（clang/mlir-opt/mlir-translate/llc）；本文环境：Python 3.9.6＋numpy 1.26.4＋Homebrew LLVM 23.1.5，macOS arm64，2026-11-14。
> **今日产出**：`code/e2e.py`（**今日核心**：gen_loop_ir_full 点循环完整展开＋golden_numpy k 序参考＋verify_e2e AOT 验证驱动，228 行）、`code/run_all.sh`（11 项测试）、`code/outputs/report.txt`（11 PASS / 0 FAIL）、`code/outputs/loop-full.mlir`（S2 完整循环 IR，34 行）、`code/outputs/e2e-run/`（端到端产物：11 个 stage 文件＋verify_driver.c——verify_e2e 可执行由 run_all.sh 现场编译生成，逐点对照输出即 report.txt TP1 段的 `C[k]=…` 行）＋本文 4 张手绘图。

## 1. 今天解决什么问题？

第 18 周前四天把 minic 从 CLI 骨架长到五阶段真实——但管道停在"可编译证明"：S2 的点循环是注释（D122 的诚实声明）、S6 验证是骨架。今天补最后两块，让计划的验收标准落地：**"打通目标项目整条链路，并与 NumPy 或 PyTorch 结果比较"**。

"打通"两个字比看起来重。昨天的管道里，`fused_matmul_bias_relu` 只是图上的一个节点名——它到了循环层要变成**真实的乘加逻辑**（bias 从哪进循环？relu 用什么 op 表达？）；到了执行层要有**真实的机器码**（clang 编译、内存布局、ABI 调用）；到了验证层要有**真实的裁判**（numpy 参考——但浮点世界里"比较"本身就需要设计）。任何一层虚了，"端到端"就是空话。

今天开发中真实踩了两个坑，都值得原样记录（第一个坑的归因还错了一次，复盘更值得记）：**其一**，第一版 golden 算出 C[1]=24.625、kernel 输出 24.25，差 0.375——当时归因"浮点舍入顺序"，复盘推翻了这个归因：本例手算友好数据的全部乘积与部分和都是 1/8 的倍数、绝对值 < 64，f32 完全精确表示，**任何求和序都得到同一个值**（numpy 实测 `relu(A@B+bias)` 与 k 序参考 12 点按位一致、最大差 0.0）；真正的换序差异只有 ±1~2 ULP（24 附近 1 ULP≈1.9e-6），差五个数量级。数值指纹给出真相：24.625 恰等于 `A@B[0,1]+bias[0]`、0.375 恰等于 bias[0]−bias[1]——第一版把 bias[0] 用在了第 1 列（索引/广播错位），不是序差。"与 numpy 比较"这个计划原话，落到 bitwise 判据上仍要求 golden 与 kernel **同序**（k 序手写）——但那防的是随机数据下的 ULP 级序差（实验 A 验证），本例的 0.375 是索引 bug，序差背不动这个锅。**其二**，`arith.cmpf` 的语法——第一版写 `cmpf ogt %a, %b`（无逗号）mlir-opt 直接拒收；正确形态是 `cmpf ogt, %a, %b`（谓词带逗号）——两个字符的差别让管道断在第一条 pass，D122 的失败诊断当场指认（`expected ','` 精确到列）。

贯穿例子不变。**输入：11 节点图＋D118 的手算友好数据；输出：一条从图 IR 到机器码的完整链路，终点是 12/12 点 bitwise 一致——外加两个深坑的现场记录。**

## 2. 先看全貌：今天的内容位于哪里？

![首个完整项目可运行版本：七个阶段全部真实，12/12 bitwise](images/01-overview.svg)

**图 1**：看三块——**顶部七阶段横条**（全部打勾：S0 读入 11 节点→S1 图优化 11→5（融合！D121）→S2 循环生成点循环写全 34 行→S3 Tiling 朴素版（tile 壳留 D125）→S4 八组 pass 胶水 0→S5 .ll/.s→**S6 验证！AOT 执行 12/12 bitwise**（红卡）——下方注明第 18 周五天的接入在这条线上会师）；**中部验证现场**五行手算对照（C[0]=22.1250＝relu(0.125+0.5×1−1×4+2×7+0+1.5×13−0.5×16)、C[1]=24.2500＝relu(−0.25+0.5×2−1×5+2×8+0+1.5×14−0.5×17) 手算锚点……每行都能笔算）；**底部**第 18 周里程碑六卡（D120 骨架→D121 S1→D122 S2~S5→D123 可观测→**D124 端到端！**→D125 对照实验（明天））＋金框定义："首个完整项目可运行版本"＝每层都有真实实现、层层咬合、端到端可验证。

把今天的主线串成 5 步：

1. **S2 补全**：gen_loop_ir_full 把点循环从注释变成真实 IR（三重循环＋bias 进 iter_args＋k 序乘加＋cmpf/select）；
2. **golden 口径**：golden_numpy 按 k 序手写（bias 先进 acc、逐次 addf）——与 kernel 逐位同序；
3. **S6 验证**：verify_e2e 生成内嵌 A/B/bias/golden 的 C driver，clang 编 .ll＋driver→执行→逐点打印对照；
4. **全链路会师**：S0→S6 一条线跑通，12/12 bitwise；
5. **坑记录**：浮点口径与 -O0 连锁两个深坑的现场与修复。

## 3. 核心概念

### 3.1 融合算子到循环的映射：没有魔法，只有语义

**一句话**：`fused_matmul_bias_relu` 展开成循环的完整答案是——三重 `scf.for`（i/j/k）＋**bias 装 k 循环的 iter_args 初值**（k=0 圈从 bias 开始累加）＋k 序乘加链（load/mulf/addf/yield）＋**cmpf ogt＋select** 收尾（relu）＋store 写回。

**类比**：菜谱的"一步到位菜"拆成步骤。 fusion 版菜谱写"宫保鸡丁一份"，展开版是"腌肉→炸花生→炒鸡丁→调汁→收锅"——**融合没有创造新语义，只是把三道工序（matmul/add/relu）的语义写进同一个循环体**，省掉中间结果的存取。**类比边界**：菜谱拆开后每步独立可查，融合展开后的循环体是**一体的**——想单独验证 relu 对不对，得看 cmpf/select 那两行（它们还在、可 grep）；但中间结果（matmul 的裸输出）**不再存在**——这正是融合的收益（少一次写回＋读回），也是调试的代价（D136 的二分定位要多走一步）。**技术对应**：gen_loop_ir_full 的关键三行——`iter_args(%acc = %bj)`（bias 初值）、`arith.addf %acc, %p`（k 序累加）、`arith.cmpf ogt, %acc, %pos`＋`arith.select`（relu）。

**当天实测证据**：TP2/TP3——S2 IR 含 cmpf/select（relu 真身）、iter_args 初值 = %bj（bias 融 k=0）；relu 活到 .ll（`fcmp/select`——D116 A4 模式在真实管道的重现）。

### 3.2 golden 的浮点口径：比较本身需要设计

**一句话**：「与 NumPy 结果比较」不能裸用 `A@B+bias`——numpy 的矩阵乘用分块/向量序（SIMD 友好），kernel 用 k 序逐次舍入，**顺序不同则舍入不同**（0.5 ULP 的差就能让 bitwise 判据翻车）；golden 必须**按 kernel 的序**（bias 先进 acc、k 升序逐次 addf）重写。

**类比**：两地称重。同一袋米，北京秤与上海秤都准（各自语义正确），但读数差 1 克（系统误差）——你不能说哪个错了，但"逐克一致"的判据就失效了。要逐克比，得**用同一把秤**（同一个求和序）。**类比边界**：秤的误差是系统的（可校准），浮点序差是**数学性的**（IEEE 754 的舍入依赖运算顺序，没有"更正确"的一方——除非看精度：k 序与向量序的误差量级相同，都是 O(K·eps)）。所以 bitwise 判据的口径声明不是妥协，是**把"比较"定义清楚**。**技术对应**：golden_numpy 的三重循环手写（不用 `@`）——`acc = bias[j]; for k: acc = float32(acc + a[i,k]*b[k,j]); c = max(acc, 0)`；kernel 侧同一序（iter_args 初值 bias＋k 升序 addf）——两侧逐位同序，12/12 bitwise 才成立。注意本例手算友好数据下两序**恰好同值**（全部中间值都是 1/8 的倍数、f32 精确表示）——序差只在随机数据下显形（实验 A）。

**当天实测证据**：坑 1 现场的复盘——numpy 实测本例数据下 `relu(A@B+bias)` 与 k 序 golden 的 12 个点按位一致（uint32 视图全同、最大差 0.0）：k 序舍入在本例**不发生**，第一版 golden 的 C[1]=24.625 不是"数学精确值"（精确值就是 24.25）而是 bias 索引错位（24.625＝`A@B[0,1]+bias[0]`，0.375＝bias[0]−bias[1]），修正索引后 12/12。k 序口径的用武之地在随机数据（实验 A：换 `standard_normal` 后 k 序值与数学精确值开始出现 0~2 ULP 的序差）。D78~D80 的浮点课（"换序≠换值"）在 S6 落地——它解释 ULP 量级的差，解释不了 0.375。

### 3.3 -O0 的连锁反应：优化开关的三种身份

**一句话**：`-O0` 的实测结果不是"慢一点"而是**管道断掉**——关掉 QDQ 清理 → quantize/dequantize 残留在图里 → S2 的支持集不含 quantize → E202 拒收。**优化开关有三种身份**：性能选项（融合——不做也能跑）、正确性前提（清理——不做后续就断）、语义守卫（合法性闸——永远不能关）。

**类比**：装修的"可选项"。刷墙颜色是纯偏好（换色不影响结构）；拆除非承重墙是条件项（拆了之后某些家具才摆得下）；承重墙是禁区（拆了楼塌）。**类比边界**：装修的一次决策影响后续工序是显性的（看得见），编译管道里"关清理→S2 断"是**隐性链式**——不看支持集清单想不到。这就是 D121 开关矩阵的深层价值：矩阵不回答性能（D125 的事），先回答**哪些开关碰得、哪些碰不得**。**技术对应**：D121 的闸0（合法性·不可关）vs 闸1~3（清理·链条前提）vs 闸4（融合·纯性能）；今天的 E202 现场是"闸1 属于链条前提"的端到端证据。

**当天实测证据**：TP6——`-O0` 终图 11 节点、S2 拒收（`E202 不支持的算子 quantize`）；默认终图 5 节点、S2 循环含 relu。

## 4. 图解核心机制

![S2 点循环解剖：bias 融 k=0、relu 的 cmpf+select、k 序累加链](images/02-mechanism.svg)

**图 2**：看两块——**左侧**是 gen_loop_ir_full 的输出关键段（16 行代码逐行着色）：外层 i/j 双循环（绿）、`%bj = load %bias[%j]`（橙·① bias 先装填）、k 循环 `iter_args(%acc = %bj)`（橙·② 初值=bias）、load/load/mulf/addf/yield（蓝·③ k 序累加链）、`cmpf ogt`＋`select`（红·④⑤ relu 真身）、store 写回；**右侧**三个语义点卡逐条对应：①② bias 融 k=0 圈（iter_args 初值机制出自 D85~D90 任务单——初值从 0.0 换成 bias[j] 是今天的落地，融合语义来自 D121 的融合合同）、③ k 序累加链（每次 addf 都是一次 IEEE 舍入——顺序即语义；golden 必须同序）、④⑤ relu 的真身（cmpf ogt 有序大于＋select；−0.0 走 else 变 +0.0——D116 A4 模式重现）。**底部金框**：计划第 124 天条目"融合算子如何映射到实际循环"的原话与答案——融合没有魔法，只是把三个节点的语义写进一个循环体。

## 5. 动手实践：11 项测试，从全链路到两个深坑

![两个深坑：golden 差值的量级诊断、-O0 的连锁反应；S6 验证的三层口径](images/03-example.svg)

**图 3**：看三块——**上左蓝框**坑 1（golden 差值诊断）：第一版 24.625 vs kernel 24.25 差 0.375——量级先行：换序差异只有 ±1~2 ULP，本例手算友好数据在 f32 里全精确、任何求和序同值，0.375 不可能是序差；数值指纹（24.625＝`A@B[0,1]+bias[0]`、0.375＝bias[0]−bias[1]）定位 bias 索引错位；而 golden 按 k 序手写（代码框四行：bias 初值、k 循环逐次 float32、max 收尾）仍是随机数据下 bitwise 判据的必要口径，D78~D80 的课在 S6 落地；**上右红框**坑 2（-O0 连锁）：直觉"慢一点"→实测"管道断掉"（-O0→闸1 关→QDQ 残留→S2 拒收 E202）——启示：有的优化开关是后续阶段能否工作的前提；**中部三层卡**（S6 验证的三层口径·D116 三层法的端到端版）：契约层（ciface 四指针签名、19 参数 ABI 拆包——D115 合同第三次独立验证）、数值层（12/12 bitwise、k 序 golden）、执行层（AOT 真实机器码、clang -O1——D118 路线 1 自动化）。底部金框：计划验收标准今天达成＋口径声明（"与 numpy 比较"加了 k 序限定）＋明天预告。

### 5.1 准备文件

```text
tutorials/week-018/day-124/
├── README.md                    ← 本文
├── images/                       ← 4 张手绘图
└── code/
    ├── e2e.py                    # 今日核心：完整循环生成＋k 序 golden＋AOT 验证
    ├── minic.py / graph_passes.py / loop_lower.py / observability.py   # 本周同款
    ├── main.graph                # 贯穿输入
    ├── gen_images.py / run_all.sh
    └── outputs/
        ├── report.txt            # 11 PASS / 0 FAIL
        ├── loop-full.mlir        # S2 完整循环 IR（34 行）
        ├── e2e-run/              # 端到端产物（11 个 stage 文件＋verify_driver.c）
        └── t-reg/                # TP7 合同回归产物（manifest＋stage 文件）
```

环境：Python 3.9.6＋numpy 1.26.4＋Homebrew LLVM 23.1.5。一键复现：

```bash
cd tutorials/week-018/day-124/code && ./run_all.sh    # 11 项，约 15 秒
```

**诚实声明**：S3 今天是**朴素版**（无 tile 壳——tile 循环的收益量化留给 D125 对照实验；朴素序的正确性由 S6 把关）。A/B/bias 数据内嵌在 driver 里（教学规模的取舍）；数据量大时 golden 生成与 driver 编译都要外置——那是真实工程的活，不在本周范围。还有一条边界要划清：**图里的 const（%1/%8）并不流入 kernel**——gen_loop_ir_full 只从图取 shape，生成的 IR 不含任何数据常量（loop-full.mlir 可证），A/B/bias 全部由 driver 以参数喂入（B 用 D118 的 1..18 数据，不是图中 %1 经 QDQ 折叠＋转置后的 6×3 值）；所以 S1 的 QDQ 数值折叠（0.3→0.296875）与转置折叠的正确性**不在 12/12 的验证范围内**——验证的是 driver 数据路径上"kernel 与 golden 同序同值"。

### 5.2 编写代码

`e2e.py` 的三个关键设计。**其一：golden 与 kernel 同序**——（节选自 e2e.py 的 `golden_numpy`，省略 numpy 导入与 a/b/bias 的 float32 构造，逐行对照以源文件为准）：

```python
def golden_numpy():
    """numpy 参考：relu(A@B + bias)——与 S1 融合算子的语义完全一致。"""
    M, N, K = 4, 3, 6
    c = numpy_zeros((M, N))          # np.zeros(..., dtype=np.float32)
    for i in range(M):
        for j in range(N):
            acc = bias[j]                      # k=0 圈从 bias 开始
            for k in range(K):
                acc = acc + a[i, k] * b[k, j]  # k 序逐次舍入
            c[i, j] = max(acc, 0.0)
    return c
```

注意**没有用 `a @ b`**——矩阵乘的库实现（BLAS）用分块/SIMD 序，与 k 序的舍入轨迹不同。三重循环慢（4×3×6 教学规模无所谓）但**序即语义**。一个诚实的边界：本例手算友好数据下两序**恰好同值**（所有乘积与部分和都是 1/8 的倍数、f32 精确表示——numpy 实测 `A@B+bias` 与 k 序参考逐位一致）；序差只在随机数据下显形（实验 A）——所以"同序"是判据的口径设计，不是本例差值的成因（坑 1 的 0.375 是 bias 索引错位，见 §1）。

**其二：driver 的 golden 内嵌**——verify_e2e 把 A/B/bias/golden 四组数据**在编译前**替换进 C 模板（`__A_DATA__` 等占位符）——driver 编译后自带裁判，执行结果直接打印 `C[k]=值 (golden 值)` 逐点对照。对照不依赖任何运行时文件（教学分发友好）。golden 的嵌入格式用 `%.9g`（9 位有效数字）——这是 f32 逐位往返所需的最少十进制位数：曾用 `%.6f` 嵌入，随机数据下相当比例的点会在"格式化→C 编译器解析回 f32"时差 1 ULP（实测 seed=124 的 12 点 golden 有 4 点往返失败），让嵌入的裁判本身失真（本例 1/8 倍数数据 `%.6f` 恰好精确，主链才没暴露——冻结的 e2e-run/verify_driver.c 即修订前 `%.6f` 格式生成，`22.125000f` 与 `%.9g` 的 `22.125f` 解析为同一 f32，本例数值不受影响）——**嵌入格式也是 bitwise 判据的一部分**。

**其三：验证的三层口径**——契约层靠签名 grep（`_mlir_ciface_main_kernel(ptr, ptr, ptr, ptr)` 四指针）、数值层靠 driver 的逐点判决（`!=` 逐点＋计数——IEEE 等值比较而非逐位比较：`-0.0 != +0.0` 为假、NaN 恒不等；本例 12 点全为正的精确值，等值与逐位恰好一致，若出现零输出点则严格逐位须改用位模式比较）、执行层靠 exit code（driver 返回 0/1）——三层各有裁判、互不越权（D116 三层法的自动化版）。

![S6 AOT 验证的数据流：driver 的 desc 喂入、kernel 的 malloc 新缓冲区、dc.alloc 上的逐点判决](images/04-verify-dataflow.svg)

**图 4**：看三块——**① C driver**（verify_driver.c）：A/B/bias/golden 四组 static 数组在编译前嵌入模板，三个输入 desc（da/db/dbias）各装 `{alloc, aligned, off, sh, st}`（rank2＝7 字段 56B、rank1＝5 字段 40B），输出 desc `dc` 的 alloc 先空着；`_mlir_ciface_main_kernel(&dc, &da, &db, &dbias)` 一声调用；**② kernel 侧**（stage-5.ll 的两个 define）：ciface 包装 load 三个 desc 拆成 19 个标量调 `@main_kernel`，kernel 自己 `malloc(48)` 新缓冲区跑 k 循环乘加＋`fcmp ogt`/`select` 收尾，**返回新描述符**——ciface 把它整个 store 回 `*out`，`dc.alloc` 从此指向 malloc 的缓冲区；**③ 判决**（driver 的 main）：先查 `dc.alloc == NULL`，再逐点 `dc.alloc[k] != GOLDEN[k]` 计数（IEEE 等值比较——本例 12 点全为正的精确值，等值与逐位一致），bad==0 → 12/12 → exit 0；底部红框＝§6 错误 3 的坑（错误版把输出 desc 填成 static C 的地址——kernel 的结果写在自己的 malloc 缓冲区里，C 数组实测全 0；定位：打印 `dc.alloc` 与 C 的地址对比）。

### 5.3 运行与观察

`./run_all.sh` 的真机输出（outputs/report.txt，11 PASS / 0 FAIL）：

```text
第 124 天：端到端 MatMul+Bias+Relu——真机报告 2026-11-14 21:40
环境：Python 3.9.6｜Darwin arm64｜Homebrew clang version 23.1.5

[TP1] 端到端：11 节点图 → 执行 → 12/12 bitwise（本日主产出）
  S1 图优化：11 → 5 节点（融合 matmul+bias+relu → fused）
  S2 循环生成：34 行（点循环写全：load/mulf/addf/store）
  S4/S5：八组 pass 全过、胶水 0 → stage-5.ll（126 行）
    C[0]=22.1250 (golden 22.1250)
    C[1]=24.2500 (golden 24.2500)
    C[2]=27.5000 (golden 27.5000)
    ...（12 点）
    C[11]=27.5000 (golden 27.5000)
    12/12 点 bitwise 一致
  S6 验证：PASS（12/12 点 bitwise 一致）
  [PASS] 端到端全链路：图 IR → 机器码 → 12/12 bitwise

[TP2] 融合语义：relu 真的在 kernel 里（cmpf+select）
  [PASS] S2 IR 含 arith.cmpf（relu 的条件）
  [PASS] S2 IR 含 arith.select（relu 的选择）
  [PASS] relu 活到了 .ll（fcmp/select）

[TP3] bias 融在 k=0 圈：iter_args 初值是 bias
  [PASS] k 循环初值 = %bj（bias 融 k=0——iter_args 机制 D85~90、融合合同 D121）

[TP4] golden 口径：k 序累加（与 kernel 逐位同序）
  [PASS] golden 按 k 序计算（bias 先进 acc）——bitwise 判据的口径正确

[TP5] C 合同：_mlir_ciface 四指针（out/a/b/bias）
  [PASS] ciface 四指针签名（D118 合同的 bias 扩展）

[TP6] -O0 vs 默认：图优化开关的端到端差异
  -O0 终图 11 节点；S2 拒收（E202 S2 点循环展开：不支持的算子 quantize（节点 %2）...）
  —— 关掉 QDQ 清理的连锁：S2 支持集不含 quantize → E202
  —— 开关的端到端影响不只是性能：有的是正确管道的前提
  默认终图 5 节点；S2 循环含 relu（融合进 kernel）
  [PASS] 开关×端到端的影响已记录（D125 将量化）

[TP7] 合同回归：D120~D123 全部不退化
  [PASS] minic 主管道退出码 0
  [PASS] E101 退出码 2
  [PASS] manifest 合同完整

汇总
  PASS: 11  FAIL: 0
  环境：Darwin arm64｜2026-11-14
```

**引文说明**：除两处标签行外与冻结的 report.txt 逐字一致——TP1 的「八组 pass」与 TP3 的通过语按修订后 `run_all.sh` 的措辞对齐（冻结的 2026-11-14 报告由修订前脚本生成，两行分别印「七 pass 全过」——该口径从未定义，实为 8 组：1 条优化＋7 条转换/清胶水——与「D85~90 任务单语义」，出处已在前置准备与图 2 拆正）；TP1 的 C[3]~C[10] 共 8 行以「…（12 点）」标注省略。

三组观察：**①S2 完整循环**（loop-full.mlir 关键段，图 2 已逐行解剖）——`iter_args(%acc = %bj)` 一行就是 bias 融合的全部秘密：k 循环的初值不再是 0.0 而是 bias[j]，第一圈累加 `-0.25 + a·b` 一步到位。**②验证现场**（driver 的逐点输出，即上面 report.txt 的 TP1 段）——每行 `C[k]=值 (golden 值)`，手算锚点 C[1]=24.25（`relu(-0.25 + 0.5×2−1×5+2×8+0+1.5×14−0.5×17)`，k 序浮点＝数学精确值——本例数据恰好精确，随机数据会显出序差）。**③-O0 连锁**（TP6）——E202 的报错原文值得读三遍：`S2 点循环展开：不支持的算子 quantize（节点 %2）`——算子名＋节点 id 把"哪里断的"指到点（D122 诊断三原则的"指认到条"）；注意今日 e2e.py 的 E202 消息不带 D122 loop_lower.py 那个"——支持集 [...] "尾巴（gen_loop_ir_full 精简了消息模板）——但"quantize 出现在 S2 输入里"本身已说明清理没跑，用户下一步（开 -O1 以上或去掉 QDQ）依然显然。

### 5.4 修改一个参数再观察

三个便宜的实验：**实验 A（换数据）**：把 A/B 换成随机数据（`rng.standard_normal`）再跑全链路——观察 bitwise 还过不过（过——k 序 golden 与 kernel 同序，且 golden 嵌入用 `%.9g` 保证 f32 逐位往返；曾用 `%.6f` 嵌入时部分点会在"格式化→解析"差 1 ULP，让裁判先失真——嵌入格式与求和序同为判据的一部分）；再看 C 值与数学精确值的差（随机数据下 0~2 ULP——k 序与精确值的序差显形）。**实验 B（去 bias）**：构造一个无 bias 的图（去掉 add 节点）走全链路——S2 生成的 k 循环初值变成 `%z = arith.constant 0.0`（iter_args 分支的另一侧）、ciface 变三指针——体会"同一份生成器的两个分支"。**实验 C（relu 换 sigmoid）**：图里加一个 `sigmoid` 节点——S2 拒收（E202：支持集不含 sigmoid）——试着在 gen_loop_ir_full 里加 sigmoid 分支（`exp` 用 `math.exp` 没有对应 arith op——你会发现 MLIR 需要 `math.exp` 方言，Lowering 管道还要 `--convert-math-to-llvm`——一条新 pass 的接入清单就此暴露）。

## 6. 常见错误与排查

**错误 1：把大差值误诊成"序差"——量级诊断排在口径诊断前面**。现象：kernel 输出 24.25、golden 24.625（或任何逐点差 0.1~0.4 的情形）。量级分析：两个合法求和序的差异是 ±1~2 ULP（24 附近 1 ULP≈1.9e-6，K=6 的顺序求最坏也在 O(K·eps)≈1e-5 以内），0.375≈2×10⁵ ULP——**绝无可能来自换序**；本例数据的全部乘积与部分和都是 1/8 的倍数、f32 精确表示，任何序都同值（numpy 实测 `A@B+bias` 与 k 序参考按位一致）。数值指纹：24.625＝`A@B[0,1]+bias[0]`、0.375＝bias[0]−bias[1]——bias 索引/广播错位（把 bias[0] 用在了第 1 列）。定位：看差值模式——随机位置、±1~2 ULP 量级、正负都有 → 序差（随机数据下的真现象）；系统性偏移或 0.1 量级大差 → 真 bug，先查索引/广播。修复：索引 bug 修 golden 的 bias 下标；真序差才按 kernel 序手写 golden（三重循环＋float32 逐次舍入）。**教训**：bitwise 有差先问"差几个 ULP"，再问"两侧同序吗"——量级是判据的第一道口径。

**错误 2：MLIR 语法两字符之差（cmpf 谓词的逗号）**。现象：`cmpf ogt %acc, %pos`（无逗号）被 mlir-opt 拒收 `expected ','`——管道断在第一条 pass。原因：谓词是**独立位置参数**（`cmpf ogt, %lhs, %rhs`），不是形容词修饰——与 `icmp eq` 同族但容易记混（D116 手写版没踩过是因为当时用教学发射器，不需要合法 MLIR 文本）。定位：D122 的失败诊断精确到列（27:33）——一秒锁定。修复：补逗号。**教训**：文本 IR 的语法细节（逗号/引号/类型标注位置）只有跑真工具才暴露——教学仿真器过、真工具炸的"仿真-真实"裂缝之一。

**错误 3：验证驱动忘了 kernel 会 malloc 新缓冲区（D118 的坑再现）**。现象：driver 声明 `static float C[12]`、构造 desc 时填 C 的地址，执行后读 C——全 0。原因：`@main_kernel` 的输出在自己的 malloc 缓冲区，ciface 按 sret 把**新描述符**写回 `*out`——C 数组从头到尾没被写过（D118 TP5 的误区，一字不差重现）。定位：打印 `dc.alloc` 与 C 的地址对比。修复：从 `dc.alloc` 读结果（verify_e2e 的 driver 正确版）。**教训**：跨天的坑会原样再现——D118 的常见错误篇今天真实重踩一遍，"阅读前车之鉴"能省一次调试，但**亲手踩过才真长记性**。

**错误 4：-O0 当"安全模式"用（语义陷阱）**。现象：想跑一个"无优化的对照"用 `-O0`——管道直接 E202 拒收，连正确性基线都拿不到。原因：-O0 把**清理类** Pass 也关了（QDQ 清理是图合法进入 S2 的前提，不是可选优化）——优化开关三种身份（性能/前提/守卫）里它是第二种。定位：E202 消息里的算子名反向读——quantize 出现在 S2 的输入里，说明清理没跑（今日 e2e.py 的 E202 只报算子名＋节点 id，不带 D122 那个"支持集"尾巴，一样够定位）。修复：对照实验用"分级开关"（`--no-fuse` 得到无融合基线、保留清理）而不是 -O0 全关——这正是 D125 对照实验的设计（四组：无优化=只关融合、仅图优化=关 Lowering、图+Tiling、全开）。**教训**：对照组的设计要保证**每组的管道都能跑通**——"关到跑不了"的对照组没有数据。

## 7. 今日练习

**必做**：

1. 实验 A（随机数据）：A/B 换 `rng.standard_normal`（固定种子）跑全链路——bitwise 应仍 12/12；再算 5 个点的数学精确值 vs k 序值的 ULP 差——体会"序差"的量级。
2. 实验 B（无 bias 图）：手写一个无 add 节点的 mini 图（matmul+relu）走全链路——对照 loop-full.mlir 的 iter_args 分支差异（`%z = 0.0` vs `%bj`）与 ciface 指针数（3 vs 4）。
3. 把今天的两个坑写成一页"前车之鉴"：坑 1（golden 口径）给 D125 的启示（性能对照的数字也要口径声明）；坑 2（-O0 连锁）给 D125 的启示（对照组设计）。

**选做（挑战）**：

4. 实验 C 进阶：给 gen_loop_ir_full 加 sigmoid 分支——列出完整接入清单（math.exp 方言、convert-math-to-llvm pass、C 侧 expf 链接）——这就是"新算子接入"的标准工作量评估练习。
5. JIT 版 S6：把 verify_e2e 改成 MCJIT 路线（D118 路线 4 的自动化）——同一份 .ll、同一个 golden、不同执行引擎，bitwise 应完全一致——为什么？（编译器不同但 IR 相同、序合同在 IR 层就定了）。

## 8. 今日验收

- [ ] 我能独立跑通端到端全链路（图 IR→S1 融合→S2 点循环→八组 pass→AOT 执行），并解释 12/12 bitwise 的每一层裁判（契约 grep/数值 driver/执行 exit code）
- [ ] 我能默写"融合算子到循环的映射"：三重 scf.for＋bias 进 iter_args 初值（k=0 语义）＋k 序乘加＋cmpf ogt＋select——并说出每一段的出处（iter_args 初值机制 D85~90／relu 的 select 模式 D116／融合合同 D121）
- [ ] 我能讲清 golden 口径问题：为什么 bitwise 判据要求两侧同序（分块序 vs k 序的 ULP 级差）、以及量级诊断为什么排在口径前面（0.375 级大差是索引 bug，不是序差）——D78~D80 浮点课的落地
- [ ] 我能复述 -O0 连锁反应的完整链条（闸1 关→QDQ 残留→S2 拒收 E202）与优化开关的三种身份（性能/前提/守卫）
- [ ] 我知道今天踩的三个坑（golden 的 bias 索引错位被误记成序差、cmpf 逗号、malloc 缓冲区）各自的定位手段（量级分析排除序差后看数值指纹、列号定位语法、地址对比判 sret）——尤其第三个是 D118 坑的原样重踩
- [ ] 我能说出"首个完整项目可运行版本"的准确含义（每层真实实现、层层咬合、端到端可验证）与它为 D125 提供了什么（正确性基线＋对照组设计约束）

## 9. 一句话总结与明天预告

今天的闭环：**问题**——第 18 周四天把 minic 长到五阶段真实，但 S2 点循环是注释、S6 验证是骨架；计划验收标准"打通整条链路并与 numpy 比较"待落地。**机制**——e2e.py 三件套：gen_loop_ir_full（点循环真实展开——融合到循环的映射完整答案：bias 进 iter_args、k 序乘加、cmpf/select 收尾）、golden_numpy（k 序参考——bitwise 判据的口径设计）、verify_e2e（AOT 驱动内嵌 golden——D118 路线 1 自动化）。**实践**——一条链 11 节点图→5 节点终图→34 行循环 IR→八组 pass→126 行 .ll→机器码→12/12 bitwise；两个深坑现场（golden 差值诊断：0.375 的差先用量级排除序差、再由数值指纹定位 bias 索引错位，k 序口径防的是随机数据的序差；-O0 连锁：E202 拒收的完整链条）。**验证**——11 PASS / 0 FAIL：端到端主链＋融合语义＋bias 语义＋口径核对＋C 合同＋-O0 对照＋四天合同回归。明天 D125 优化开关对照实验：四组开关（无优化/仅图优化/图+Tiling/全开）× 正确性 × 性能 × 阶段收益表——今天的 12/12 是正确性基线，明天的四组对照要回答"每层优化各值多少"；kernel 级计时（同进程反复调用、中位数口径）也明天补上——D118 挂账的"教学规模不可计时"到期兑付。

> **本周进度卡**：D120 CLI 骨架（25/25）→ D121 S1 图优化（25/25）→ D122 S2~S5（25/25）→ D123 可观测（12/12）→ **D124 端到端（11/11，12/12 bitwise）** → D125 对照实验 → D126 复盘。

<!-- tutorial-review: v1 -->

<!-- technical-review-applied: v1 -->
