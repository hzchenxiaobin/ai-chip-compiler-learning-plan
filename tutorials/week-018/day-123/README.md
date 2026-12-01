# 第 123 天：IR Dump 与可观测性——四级粒度、改写记录与时间线：从"有文件"到"可观测"

> **今日目标**：完成本教程后，你能做到五件事——设计并实现 **dump 四级粒度**（Observability.LEVELS 的 off/stages/passes/full——CLI 形态 `--dump-ir=<level>` 的接线是 minic 后续日的工作：off 零文件（CI 常规跑：只看退出码）→ stages 阶段级 2 文件（stage-5.ll/.s，够回答"结果对不对"）→ passes 级 11 文件＋8 条改写记录（D122 行为＋"哪一步出的问题"与"为什么长这样"）→ full 级今天与 passes 行为相同（diff 统计是预留位——练习 6 的方向）），并说清**粒度选择的经济学**（文件数不是越多越好——每个文件都要有人读；默认给 stages 是"为最常问的问题配最低代价的答案"）；复现**八条 pass 的改写记录**（每条 pass 前后 IR 的 op 分布 diff 压缩成一句话：`canonicalize+csi: 16→3 op（arith.constant -9, scf.for -4, func.return -1）`、`finalize-memref-to-llvm: 3→21 op（llvm.struct +9, insertvalue +7, ptr +6, constant +5）`——**"这条 pass 到底改了什么"一句话可答**；注：`csi` 是 D122 PASSES 表沿用的合成名，实为 `cse` 的笔误——该条实际跑 `--canonicalize --cse`）；解读**「结构无变化」也是信息**（八条 pass 里四条记录无变化——scf→cf 与 cf/arith/index 转换不是没干活，是前面的 pass 已清光残留；"无变化"＝"这条防线本次没有敌人"，对 D136 二分定位是直接可排除项）；读出**时间线**（11 个计时点：S2 4.6ms、八条 pass 各 ~40ms（进程启动为主——in-process PassManager 的教学取舍）、translate 39.7ms、llc 22.5ms、总 ≈390ms——"哪一步最贵"查表可得，D125 对照实验的地基）；独立运行 `./run_all.sh` 复现 **12 项测试**（TP1 四级粒度矩阵、TP2 改写记录逐条、TP3 时间线落盘、TP4 观测点与调试场景对应、TP5 枚举可编程消费）。
> **预计时间**：学习 35 分钟＋实践 50 分钟
> **前置准备**：D122 的 11 个 stage 文件（今天可观测性的地基——文件已在，缺的是"改了什么/多贵/要不要留"三层）、D117 的 census（今天 op_distribution 的参照——census 是行锚定的 op 计数，op_distribution 是全文文本计数，口径差异见 3.2）、D121 的审计日志（S1 的改写记录——今天把它推广到 S4 的八条 pass）。工具：python3＋本机 LLVM；本文环境：Python 3.9.6，Homebrew LLVM 23.1.5，macOS arm64，2026-11-14。
> **今日产出**：`code/observability.py`（Observability 类＋四级粒度＋op 分布 diff＋计时＋可观测版管道 run_s45_observed，约 240 行）、`code/run_all.sh`（12 项测试）、`code/outputs/report.txt`（12 PASS / 0 FAIL）、`code/outputs/level-matrix.json`（四级粒度×文件数×记录数矩阵）、`code/outputs/timeline.txt`（11 个计时点）、`code/outputs/obs-{stages,passes,full}/`（三级实际产物目录；obs-off 零文件是空目录，git 不跟踪）＋本文 4 张手绘图。

## 1. 今天解决什么问题？

D122 结束时 minic 一条命令落盘 11 个 stage 文件——但"有文件"≠"可观测"。三个真实问题还答不上来：**用户问"这条 pass 到底改了什么"**——要开两个文件肉眼 diff；**CI 问"能不能别留这么多文件"**——每次编译 11 个文件，回归跑 500 次就是 5500 个；**D125 要问"各阶段耗时多少"**——minic 的 manifest.json 里一个数字都没有。计划今天条目写得直白："阶段 Dump、Pass 日志和调试信息的可读性；为每个关键阶段输出独立 IR 文件，文件名包含阶段序号"——后半句 D122 已做，今天做前半句：**可读性**。

可观测性设计的核心立场（今天反复回到）：**每个观测点都要对应一个真实调试场景**。不是为了"多打日志"——日志没人读就是负债。四类问题配三个实现层级（结果对不对→stages；哪一步出的问题／为什么长这样→passes；哪一步最贵→时间线），粒度分层是因为代价不同（stages 免费、passes 便宜——改写记录只是计数；真要全文 diff 得开两份文件读，那是 full 级预留的活，今天没实现）。**这个立场本身就是面试考点**：给你一个编译器加可观测性，加什么？（答：先列调试场景，再配观测点——顺序反了就是日志倾倒）。

贯穿例子不变（11 节点图全管道）。**输入：D122 的管道；输出：一个 Observability 层——四级粒度、八条 pass 的改写记录（一句话/条）、11 点时间线，外加一份"粒度×代价×用户"矩阵。**

## 2. 先看全貌：今天的内容位于哪里？

![可观测性四级粒度：从零文件到每条 pass 的改写记录](images/01-overview.svg)

**图 1**：看三块——**顶部四级阶梯**（从左到右上升：off 零文件（红）→ stages 阶段级 2 文件（橙）→ passes 级 11 文件＋8 条改写（蓝）→ full 级今天与 passes 相同（绿——diff 统计是预留位））；**中部四张问答卡**：stages 够答"结果对不对"（stage-5.ll 拿去 diff/执行，D118 四条路线直接可用）、passes 级答"哪一步出的问题"（逐条 pass 的 IR 链，D136 二分定位的地基）与"为什么长这样"（改写记录：每条 pass 改了什么）、时间线答"哪一步最贵"（11 个计时点，off 之外各级都记，D125 要报各阶段开销）；**底部金框**实测矩阵（off=0／stages=2／passes=11+8 记录／full 与 passes 完全相同）与时间线摘要（S2 4.6ms、八条 pass 37.7~45.7ms、总 ≈390ms）。

把今天的主线串成 5 步：

1. **定粒度**：四级枚举与各自语义（off=CI、stages=默认、passes=调试与复盘——full 今天与 passes 行为相同，diff 统计预留）；
2. **改写记录**：op_distribution（方言级计数）＋diff_dist（前后差）——每条 pass 一句话；
3. **时间线**：perf_counter 包住每个 subprocess——11 点落盘 timeline.txt；
4. **集成**：run_s45_observed 在 loop_lower 之外包观测层（横切面不侵入业务管道——AOP 教学版）；
5. **验证**：四级矩阵实测＋改写记录逐条核对＋时间线落盘＋"无变化也是信息"的解读。

## 3. 核心概念

### 3.1 粒度分级：为最常问的问题配最低代价的答案

**一句话**：dump 不是开关而是**旋钮**——四级粒度对应多类调试场景，代价从零到全量（今天的实现里 full 与 passes 行为相同——diff 统计是预留位）；默认值的选择标准是"最常问的问题"（结果对不对）配最低代价（stages 级 2 个文件）。

**类比**：医院的检查套餐。体检（off——只要结论）、门诊（stages——关键报告）、专科（passes——全套检查单）、会诊（full——检查单＋病程记录＋逐项分析）。让所有人都会诊，医院先垮。**类比边界**：医院的套餐是**商业分层**，编译器的粒度是**认知分层**——stages 级用户不需要知道有八条 pass；passes 级用户正在跟某条 pass 搏斗。粒度切换的成本要趋近零（一个参数），否则用户会"用最高级以防万一"（可观测性退化为日志倾倒）。**技术对应**：`Observability.LEVELS = ("off", "stages", "passes", "full")`；文件策略跟着走（off 全临时目录、stages 只回写阶段文件、passes/full 落盘全部）。

**当天实测证据**：level-matrix.json——`off: {files:0, dumps:0, rewrites:0}`、`stages: {files:2, dumps:2, rewrites:0}`、`passes: {files:11, dumps:11, rewrites:8}`、`full: {files:11, dumps:11, rewrites:8}`——**full 与 passes 两行完全相同**：四层语义在今天的实现里实际是三层（off/stages/【passes≡full】），full 的 diff 统计没有实现（obs-full/ 与 obs-passes/ 的 11 个文件逐一相同）。

### 3.2 改写记录：pass 前后 IR 的 diff 压缩成一句话

**一句话**：每条 pass 跑完，对比前后的 op 分布（方言级计数），把差值按绝对值降序压缩成一句——**"canonicalize: 16→3 op（arith.constant -9, scf.for -4, func.return -1）"**——用户扫一眼就知道这条 pass 干了什么。

**类比**：超市小票。不需要看每件商品在货架上的样子（IR 全文），小票告诉你"这次买了什么"（增量）。**类比边界**：小票是交易流水（全量），改写记录是**diff**——只报变化；而且 op 计数是**有损压缩**（`scf.for -4` 不告诉你删的是哪几个、为什么删——真想看全文 diff 要自己打开前后两个文件，full 级并不会替你自动做这件事，diff 统计是预留位）。一句话记录的承诺是"**有变化必可感知**"，不是"变化全可解释"。**技术对应**：`op_distribution()` 用无锚正则统计方言名的**文本出现次数**——不是 D117 census 的行锚定 op 口径：类型串、注释也会被计入（`llvm.struct +9` 全部来自类型位置、`scf.for -4` 里有 1 个来自注释——口径细节见 5.3①）；`diff_dist()` 求键值差；`Observability.rewrite()` 组装成 note＋detail（note 是人话、detail 存结构化 delta 列表——今天的消费口是 TP2 打印 note；delta 列表留在 records 里，落盘口预留）。

**当天实测证据**：八条记录全文（report.txt TP2）——canonicalize 16→3（常量折叠，实际删 12 个 op——记录里的 13 有 1 个计数伪影，见 5.3①）、finalize-memref 3→21（描述符展开膨胀 7 倍）、convert-func 21→48（签名拆包）、reconcile 48→47（胶水最后一步）。

### 3.3 「结构无变化」也是信息：按需转换的可见证据

**一句话**：八条 pass 里四条记录"结构无变化"（convert-scf-to-cf 与 cf/arith/index 转换）——**不是 pass 没干活，是前面的 pass 已把本图的对应残留清光**；"无变化"＝"这条防线本次没有敌人"，这是按需转换（lazy conversion）语义的可见证据。

**类比**：海关的 X 光机。今天没有违禁品过机——机器照常运转、屏幕全绿；"全绿"不是机器坏了，是**这个航班干净**。**类比边界**：X 光机的"全绿"没有额外信息（违禁品出现是随机的），编译器的"无变化"**可以归因**——本图的 scf/cf/arith/index 残留为零可以直接追到 canonicalize：三个空 scf.for 与九个常量全被它删光（D117 的管道顺序合同让后面的 pass 常常空手而归）。**技术对应**：四条无变化记录的可追溯解释——scf.for 已被 canonicalize 删光（convert-scf-to-cf 没有循环可转——它的活是把 scf.for 转成 cf.br 控制流，这次没有输入）、cf 层无 cf.br 残留（同理，循环没了控制流也没了）、arith/index 常量同样已被 canonicalize 清场（finalize-memref 反而以 i64 形态新建了 5 个 llvm.mlir.constant——不是"带走"是"重建"）。**对 D136 的价值**：二分定位时"无变化"的 pass 可以直接排除嫌疑——改写记录就是现成的排查清单。

**当天实测证据**：TP2 的四条"结构无变化"行＋图 2 底部的四条解读。

### 3.4 时间线：教学量级的诚实声明

**一句话**：11 个计时点把"哪一步最贵"变成查表题——但教学版每条 pass ~40ms 的**主体是进程启动**（八次 fork+exec），真实 MLIR 的 in-process PassManager 对本图这种几十 op 的小模块通常能把单条 pass 压到 µs~亚 ms 级（量级依赖 IR 规模与 pass 类型——练习 5 用 `--mlir-timing` 实测）；时间线的结构（哪步记时、怎么汇总）是真的，绝对数值是教学量级。

**类比**：用玩具秒表测百米——测出来的"世界纪录"没有意义，但"起跑/途中/冲刺各占多少"的结构比例有意义。**类比边界**：教学秒表至少测的是同一个人跑同一条道（同一台机器、同一个输入）；跨机器的绝对值对比无意义，**同机内的相对值**（这条 pass 比那条贵 10%）在进程启动主导的量级下也不可靠——真正可靠的结论要到 D125（同进程反复调用的 kernel 级计时）。**技术对应**：`Observability.timing()` 用 perf_counter 包 subprocess；时间线由 run_all.sh TP3 调 `obs.timeline()` 导出为 outputs/timeline.txt（`manifest_section()` 预留了按 what 聚合的 `timeline_ms` 字段，今天未接线）。

**当天实测证据**：timeline.txt——S2 4.6ms、八条 pass 37.7~45.7ms、translate 39.7ms、llc 22.5ms、总 ≈390ms；最慢是 canonicalize+csi 45.7ms，最快是 reconcile 37.7ms，差 (45.7−37.7)/37.7≈21%——而四条什么都没干的 pass 也要 38.4~39.9ms，与最忙的 pass 几乎同价，量级被进程启动抹平的直接证据。

## 4. 图解核心机制

![改写记录机制：pass 前后 IR 的 diff 压缩成一句话；八条 pass 的真实记录](images/02-mechanism.svg)

**图 2**：看三块——**顶部机制流程**四步：①pass 前 IR 过 op_distribution（方言名文本计数）→②pass 后再数一遍→③diff_dist 求键值差（按绝对值降序）→④组装成一句话（"canonicalize: 16→3 op（arith.constant -9, scf.for -4, ...）"）；**中部八行真实记录**（TP2 实测）：canonicalize 16→3（红——大幅削减）、scf→cf 3→3 无变化（灰）、finalize-memref 3→21（橙——描述符展开膨胀）、convert-func 21→48（橙——签名拆包）、cf/arith/index 各 48→48 无变化（灰——加上 scf→cf 共四条无变化）、reconcile 48→47（绿——胶水最后一步）；**底部金框**三个读记录的收获：canonicalize 一条实际砍 12 op（教学版循环壳常量全折叠——记录里的 -13 含 1 个计数伪影，见 5.3①）、memref→LLVM 膨胀 7 倍（D115 的 5 字段描述符×insertvalue）、四条"无变化"说明按需转换的防线语义。

## 5. 动手实践：12 项测试，从粒度矩阵到时间线

![时间线与无变化记录：11 个计时点、按需转换的可见证据](images/03-example.svg)

**图 3**：看三块——**左框时间线条形图**（timeline.txt 实测）：S2 4.6ms（绿）最矮、八条 pass 37.7~45.7ms（蓝，canonicalize 橙色最慢 45.7ms）、translate 39.7ms＋llc 22.5ms（红）——底部注明量级诚实声明（每条 ~40ms 主体是进程启动；进程内 pass 对本图规模通常在 µs~亚 ms 级，练习 5 实测）；**右上橙框**"无变化也是信息"：四条记录的成因链（前面 pass 清光残留→这条防线没有敌人）＋对 D136 的价值（二分定位时无变化的 pass 直接排除）；**右下紫框**粒度×代价×用户矩阵：off=CI 回归（只看 exit code）、stages=开发日常（结果 diff）、passes=调试 Lowering（IR 链＋改写记录）、full=今天与 passes 相同（diff 统计预留）——默认给 stages 的经济学。

### 5.1 准备文件

```text
tutorials/week-018/day-123/
├── README.md                    ← 本文
├── images/                       ← 4 张手绘图（01~03 由 gen_images.py 生成）
└── code/
    ├── observability.py          # 今日核心：Observability 层＋四级粒度＋run_s45_observed
    ├── minic.py                  # minic 0.2.0（D122 同款；--dump-ir 仍是布尔开关，未接观测层）
    ├── loop_lower.py / graph_passes.py / main.graph   # D121/122 同款
    ├── gen_images.py             # 01~03 三张 SVG 生成脚本
    ├── run_all.sh                # 12 项测试
    └── outputs/
        ├── report.txt            # 12 PASS / 0 FAIL
        ├── level-matrix.json     # 四级粒度矩阵（实测）
        ├── timeline.txt          # 11 个计时点
        └── obs-{stages,passes,full}/  # 实际产物目录（obs-off 零文件是空目录，git 不跟踪）
```

环境：Python 3.9.6＋Homebrew LLVM 23.1.5。一键复现：

```bash
cd tutorials/week-018/day-123/code && ./run_all.sh    # 12 项，约 10 秒
```

**诚实声明**：时间线的绝对值是教学量级（进程启动主导）；改写记录的 op 计数是**有损摘要**（"scf.for -4"不指认删的是哪几个——真想知道要自己打开前后两个文件 diff，full 级不会替你自动做）。四级粒度的行为差异全部实测入档（level-matrix.json）。

### 5.2 编写代码

`observability.py` 的三个关键设计。**其一：观测层在管道之外**——

```python
def run_s45_observed(loop_ir: str, out_dir: str, llvm_bin: str = "",
                     obs_level: str = "stages") -> dict:
    """loop_lower.run_s45 的观测版：同逻辑，但每步记录 dump/rewrite/timing。"""
    from loop_lower import find_tool, PASSES
    obs = Observability(obs_level, out_dir)
    ...
    for name, flags in PASSES:
        t1 = time.perf_counter()
        r = subprocess.run([mlir_opt, cur_path] + flags + ["-o", nxt], ...)
        dt = time.perf_counter() - t1
        ...
        new_text = open(nxt).read()
        obs.rewrite("S4", name, cur_text, new_text)   # 改写记录
        obs.timing("S4", f"pass {name}", dt)           # 时间线
        if obs_level in ("passes", "full"):
            obs.dump("S4", os.path.basename(nxt), new_text)
```

没有改 loop_lower 的任何一行——观测是**横切面**（AOP 教学版）：业务管道保持纯粹、观测层可整体摘除。代价是两份 run_s45 逻辑并存（真 AOP 用装饰器/上下文管理器统一——练习 4）。

**其二：文件策略跟 level 走**——off 全部临时目录（跑完即焚）、stages 只回写阶段文件、passes/full 落盘全部。注意 stage-2 的 dump 在 off/stages 级去 tmpdir——**观测不到的东西不留痕**，与"现场只属于本次"（D122）一脉相承。跑完即焚是真的焚：临时目录在 `finally` 里 `shutil.rmtree`（成功失败都清——`mkdtemp` 的目录本要调用者负责删除，不清就是往 /tmp 泄垃圾，见错误 1；失败诊断靠 `pipeline-error.txt` 的 stderr 全文，要中间现场就升 passes 级重跑）。

![四级文件策略：11 个管道产物在不同粒度下的去向](images/04-file-policy.svg)

**图 4**：看三行——**off 行（红）**：pass 链的 11 个文件全部写进 `tempfile.mkdtemp()` 的临时目录（跑完即焚——finally 里 rmtree），`out_dir` 只清旧不写新（0 个文件）；**stages 行（橙）**：pass 链仍在临时目录，`obs.dump` 只把 `stage-5.ll`、`stage-5.s` 两个阶段末文件回写（2 个文件）；**passes/full 行（蓝）**：`workdir = out_dir`，11 个文件全部落盘并同步记录改写。底部金框是 level-matrix.json 的实测行（0／2／11＋8／11＋8）——「观测不到的东西不留痕」的文件流版本。

**其三：机器可读与人话双轨**——`Observation` 每条记录带 `note`（人话："canonicalize+csi: 16→3 op（...）"）与 `detail`（结构化：delta 列表、毫秒数）——**同一事实两种投影**，脚本查表、人类扫行。今天的消费口：`rewrites()` 取 note 进报告（TP2 打印）、`timeline()` 取计时进 timeline.txt（TP3 落盘）；`manifest_section()` 预留了 manifest 形态的导出（`rewrites`/`timeline_ms` 字段），今天未接线——delta 列表还留在 records 里没有落盘口。

### 5.3 运行与观察

`./run_all.sh` 的真机输出（outputs/report.txt，12 PASS / 0 FAIL）：

```text
第 123 天：IR Dump 与可观测性——真机报告 2026-11-14 21:32
环境：Python 3.9.6｜Darwin arm64

[TP1] dump 粒度四级：off=0 / stages=2 / passes=11 / full=11+记录
  off:    files=0  dumps=0  rewrites=0
  stages: files=2  dumps=2  rewrites=0
  passes: files=11  dumps=11  rewrites=8
  full:   files=11  dumps=11  rewrites=8
  [PASS] off 级零文件（CI 常规跑）
  [PASS] stages 级 2 个文件（stage-5.ll/.s）
  [PASS] passes 级 11 个文件（D122 全量）

[TP2] 改写记录：每条 pass 一句话（op 增删）
  canonicalize+csi: 16→3 op（arith.constant -9, scf.for -4, func.return -1）
  convert-scf-to-cf: 3→3 op（结构无变化）
  finalize-memref-to-llvm: 3→21 op（llvm.struct +9, llvm.insertvalue +7, llvm.ptr +6, llvm.mlir.constant +5）
  convert-func-to-llvm: 21→48 op（llvm.struct +26, llvm.ptr +20, llvm.extractvalue +19, llvm.load +3）
  convert-cf-to-llvm: 48→48 op（结构无变化）
  convert-arith-to-llvm: 48→48 op（结构无变化）
  convert-index-to-llvm: 48→48 op（结构无变化）
  reconcile-unrealized-casts: 48→47 op（llvm.struct -1）
  [PASS] canonicalize 的改写被记录（16→3，常量折叠）
  [PASS] memref 转换的膨胀被记录（3→21，描述符展开）
  [PASS] 无操作 pass 也如实记录（'结构无变化'）

[TP3] 时间线：11 个计时点落盘 timeline.txt
  计时点 11 个，管道总耗时 ≈ 390 ms
  [S2] S2 循环生成: 4.6 ms
  [S4] pass canonicalize+csi: 45.7 ms
  [S4] pass convert-scf-to-cf: 39.7 ms
  [S4] pass finalize-memref-to-llvm: 37.9 ms
  ...（全部 11 点见 outputs/timeline.txt）
  [PASS] 时间线落盘 timeline.txt（11 个计时点）

[TP4] 观测点与调试场景的对应（每条记录回答一个真实问题）
  [PASS] 「常量都折叠了吗」→ canonicalize 记录 arith.constant -9
  [PASS] 「描述符何时进场」→ finalize-memref 记录 llvm.struct +9
  [PASS] 「哪条 pass 最贵」→ 时间线可查（教学量级 ~40-55ms/条）

[TP5] 四级粒度枚举可编程消费（minic 的 --dump-ir CLI 接线待后续日）
  [PASS] 四级枚举可编程消费
  [PASS] 粒度×代价矩阵入档 level-matrix.json

汇总
  PASS: 12  FAIL: 0
```

三组观察：**①改写记录怎么读**（图 2 的八行）：`16→3` 一条 canonicalize 实际删掉 12 个 op——8 个 index 常量（`%c0/%cM/%cN/%cK/%cTM/%cTN/%cTK/%c1`）＋1 个 f32 常量（`%zero`）＋3 个空循环壳（教学版循环体是注释，空 scf.for 整个被删）。记录里的"-13"有 1 个是计数伪影：`scf.for -4` 的第 4 次出现在文件头注释里（op_distribution 是全文文本匹配，注释也计入），`func.return -1` 则是 return 换了短打印没被匹配（op 还在——stage-4-03 第 4 行的裸 `return %alloc` 就是它）；按 op 语义其实是 16→4。`3→21` 膨胀七倍——一个 memref.alloc 展开成 malloc＋7 次 insertvalue＋描述符字段（D115 的合同在 op 数上的投影）；`21→48` 再翻倍——三个 strided memref 签名（%a 7 个＋%b 7 个＋%bias 5 个）拆成 19 个裸参数＋重打包（三个描述符各 load 一次、extractvalue 19 次——正是 delta 里的 +3/+19）。**②时间线怎么读**：八条 pass 全部落在 37.7~45.7ms 的窄带——四条什么都没干的 pass 也要 38.4~39.9ms，最忙的 canonicalize 45.7ms 只比它们贵 ~15-19%，干不干活价格几乎一样，量级被进程启动（fork+exec＋动态链接）主导的直接证据。S2 的 4.6ms 是 11 个点里唯一不含子进程启动的点——但它量的也不是"循环生成"（gen_loop_ir 在计时区间外、由调用方先行执行，这个标签名不副实），是 import tempfile＋mkdtemp＋写 stage-2 文件的 Python 杂务。**③"无变化"的四条**：scf→cf＋cf/arith/index——成因链见 3.3；D136 二分定位时它们直接出局。

### 5.4 修改一个参数再观察

三个便宜的实验：**实验 A（改图结构看改写记录变化）**：把 main.graph 里的 bias 链去掉（删 `%8` 的 const 与 `%9` 的 add，`%10 = relu %7` 直连 matmul）再跑一次 full 级，diff 两份改写记录——哪几条变了？（本机实测：canonicalize 一条不变——常量数量没动；convert-func 从 21→48 缩到 21→42，`llvm.extractvalue` 从 +19 缩到 +14——少拆一个一维描述符的 5 个字段；体会"改写记录是管道行为的指纹"）。反过来只改 tile（`--tile 8,8,8` 钳制为 4,3,6 对比 2,3,6）记录一条都不变——tile 只改常量值不改结构，可先跑 `gen_loop_ir` 对比两份 IR 验证（唯一差异是 `%cTM` 的值：4 对 2）。**实验 B（stages 级够不够）**：拿 obs-stages 的 stage-5.ll 走 D118 的四条执行路线——确认"结果对不对"stages 级真能答（能——.ll 就是全部）；再试答"为什么 .ll 里没有 scf"（不能——那要 passes 级的中间链）。**实验 C（时间线的噪声）**：连跑三次 full 级，对比 timeline.txt 的三条——同一 pass 波动多少？（教学量级下 ±10% 常见——这是"绝对值不可靠"的亲手验证；D125 会建立中位数口径）。

## 6. 常见错误与排查

**错误 1：off 级"零文件"不干净（残留上次的全量）**。现象：off 级（`run_s45_observed(..., obs_level="off")`——四级粒度今天的入口是这个 Python 参数，minic 的 `--dump-ir` 还是布尔开关）跑完目录里还有 11 个 stage 文件。原因：第一版 off 只是不写新文件，**旧文件没人清**——上次 passes 级运行的产物冒充本次现场。定位：`ls` 计数与 level-matrix.json 对不上。修复：文件策略统一——off/stages 级的 pass 链走临时目录（跑完即焚：临时目录在 finally 里 `shutil.rmtree`，成败都清——不清理的话垃圾只是从 out_dir 挪到 /tmp，`mkdtemp` 的目录本要调用者负责删除）＋开头清旧（与 D122 陈旧清理同源）。**教训**：粒度承诺是双向的——不仅"高级别多给"，还要"低级别真少给"；off 级留着文件等于 CI 每次跑都在积累垃圾——留 out_dir 或留 /tmp 同罪。

**错误 2：把改写记录当语义等价证明**。现象：看到"reconcile: 48→47"就宣称"这条 pass 语义安全"。原因：op 计数 diff 只证明**数量变化**，不证明**语义保持**——名字与计数都不变的改写记录才显示"无变化"（本机实测：把 `arith.constant 1.0` 改成 `2.0`、或交换两个操作数的顺序，delta 为空；反过来把 arith.addf 改名成 arith.ori 会立刻被抓到——`arith.ori +2, arith.addf -2`，改名重写恰恰可感知）。定位：问自己"这条记录能区分语义改写与数量改写吗"（不能）。修复：语义等价的证明靠**验证层**（位等价测试 D121 TP6、D124 的 golden 对照）——改写记录回答"改了什么"，验证层回答"改得对不对"，两层各司其职不可互替。**教训**：可观测性给的是**线索**不是**判决**——线索缩短排查路径，判决交给测试。

**错误 3：时间线的"最慢 pass"结论过度自信**。现象：报"canonicalize+csi 是瓶颈，需要优化"。原因：45.7ms 里大头是进程启动（fork+exec+动态链接），pass 本体可能只有几 ms——教学量级下排序结论几乎全是噪声。定位：对照实验——把一条"无变化"的 pass（它什么都没干）的耗时与"最忙"的 pass 比（四条无变化的 pass 也要 38.4~39.9ms，与最忙的 45.7ms 差距只有 ~15-19%——那就是启动成本主导）。修复：教学版只报结构不报排名；真正的性能归因等 D125（同进程 kernel 级计时）与 D149（时间分解）。**教训**：计时之前先问"我测的是什么"——D107 的测量纪律在可观测性上的投影。

**错误 4：观测层侵入业务管道（改 loop_lower 加回调）**。现象：为了记录改写，把 rewrite 调用塞进 loop_lower.run_s45 的循环体——业务代码与观测代码缠在一起。原因：没有先想清楚横切面归属。定位：review loop_lower.py——如果它 import observability，就是侵入。修复：观测版管道在外面**包一层**（run_s45_observed 复制管道骨架加观测点）——loop_lower 保持零观测依赖。**教训**：AOP 的朴素实现就是"包一层"——代价是两份骨架并存（改 PASSES 要同步两处）；练习 4 的装饰器方案消掉这个代价。

## 7. 今日练习

**必做**：

1. 实验 A（结构指纹）：把 main.graph 的 bias 链去掉（删 `%8` const 与 `%9` add，`%10 = relu %7` 直连）再跑 full 级，diff 两份改写记录——哪几条记录变了？哪几条不变？为什么？（提示：签名少一个 memref<3xf32> 描述符——convert-func 的拆包账单缩水；canonicalize 不变——常量数量没动。另试只改 tile：两种 tile 的改写记录一条都不变，因为 tile 钳制后只改常量值不改结构）
2. 手工补一条观测点：给 S1 图优化加改写记录（S1 的 audit 日志已有——把它转成 Observability.rewrite 的格式：闸1 的记录应该是"QDQ 清理: 11→9 节点（quantize -1, dequantize -1）"）——体会横切面在 S1 侧的落点。
3. 实验 C（计时噪声）：连跑三次记下 canonicalize 的耗时，算波动范围——写一句话结论（"±x%，教学量级不可排名"）。

**选做（挑战）**：

4. 装饰器统一：写一个 `@observed` 装饰器把 run_s45 的每条 pass 自动包上 rewrite/timing——消掉"两份骨架"的代价（提示：functools.wraps＋PASSES 表驱动）。
5. 研究 `mlir-opt --mlir-timing` 与 `--mlir-time-passes`：跑一遍真工具的计时，对比 minic 的教学版——真实的 pass 耗时在什么量级？进程启动占比多少？（印证 3.4 的声明——本文环境的量级断言以此为准）
6. full 的 diff 统计：给 Observability 补上 full 独有的产物（例如用 difflib 把每条 pass 前后 IR 的 unified diff 落盘到 obs-full/）——让 full 真正区别于 passes（今天四级在实现里是三层：full≡passes，见 3.1 实测证据）；改完更新 level-matrix 的 full 行。

## 8. 今日验收

- [ ] 我能默写四级粒度的语义与代价（off=CI 零文件、stages=默认 2 文件、passes=11 文件＋8 记录、full=今天与 passes 相同——diff 统计是预留位），并说出默认选 stages 的理由（最常问的问题配最低代价）
- [ ] 我能读改写记录回答三个问题：canonicalize 砍了什么（16→3，实际删 12 op——常量折叠）、描述符何时进场（finalize-memref 3→21）、胶水最后一步干了什么（reconcile 48→47）
- [ ] 我能解释"结构无变化"四条记录的成因链（前面 pass 清光残留→按需转换空手而归）以及它对 D136 二分定位的价值（直接排除）
- [ ] 我知道时间线的教学量级声明：~40ms/条主体是进程启动（无变化的 pass 与最忙的 pass 几乎同价），进程内 pass 对本图规模通常在 µs~亚 ms 级——结构可读、绝对值不可排名
- [ ] 我能说出可观测性设计的核心立场（每个观测点对应一个真实调试场景——顺序反了就是日志倾倒）与改写记录的边界（线索不是判决，语义等价靠验证层）
- [ ] 我独立跑通 12 项测试并理解"观测层在管道之外"的 AOP 朴素实现及其代价（两份骨架）

## 9. 一句话总结与明天预告

今天的闭环：**问题**——D122 落盘了 11 个 stage 文件，但"有文件"≠"可观测"：改了什么/多贵/要不要留三个问题答不上来。**机制**——Observability 层外挂管道（AOP 朴素版）：四级粒度（off/stages/passes/full——文件策略跟 level 走，低级别真少给；full 今天与 passes 相同）、改写记录（op 分布 diff 压缩成一句话/条）、时间线（11 计时点落盘 timeline.txt）。**实践**——run_s45_observed 复用 loop_lower 的 PASSES 表逐条观测：canonicalize 16→3（实际删 12 op）、finalize-memref 3→21（描述符展开）、四条"无变化"（按需转换的可见证据）、总 ≈390ms（进程启动主导的教学量级）。**验证**——12 PASS / 0 FAIL：四级矩阵实测（0/2/11/11 文件）、八条记录逐条、时间线落盘、观测点×调试场景对应。明天 D124 端到端 MatMul+Bias+Relu：S6 验证接入（golden 逐点 bitwise）、S2 点循环补全展开（今天注释形式的肉）、打通"输入图→执行→与 numpy 对照"的最后一步——**第 18 周的顶点日**。

> **本周进度卡**：D120 CLI 骨架（25/25）→ D121 S1 图优化（25/25）→ D122 S2~S5（25/25）→ **D123 可观测性（12/12，四级＋记录＋时间线）** → D124 端到端 → D125 对照实验 → D126 复盘。

<!-- tutorial-review: v1 -->

<!-- technical-review-applied: v1 -->
