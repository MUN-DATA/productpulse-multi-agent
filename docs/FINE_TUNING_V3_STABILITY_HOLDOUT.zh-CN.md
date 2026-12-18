# v3 稳定性与首次冻结测试

2026-11-23；状态 In Progress。用户要求继续并扩大本轮推进范围。
当前执行入口已改为下文“超时修复批次”；最初的v3_repeats批次已经工程失败，禁止重复启动旧入口。
前置证据为[单种子边界实验](FINE_TUNING_V3_BOUNDARY_PROTOCOL.zh-CN.md)：
45/45训练、21/21语义开发、同基座Few-shot14/21。该结果仅为已知合成开发集表现。

## 最小设计

独立训练种子改变LoRA初始化、随机打乱等随机过程，用来检查结果是否依赖一次幸运训练。
它不是独立业务案例，也不是独立人工复核。输入仍为命题与原始证据，输出仍为
supported/refuted/insufficient，审批与写入不属于分类器权限。

固定原seed20261120作为提名候选；另补20261121、20261122，不选最高分种子。
新增配置与原配置仅seed、adapter输出目录不同：同45条训练、同Prompt、fresh base、
batch3、180步、lr1e-4、rank8等均不变。训练数据与旧评估资产只读。
两轮质量失败仍完成所有预定种子并报告；工程错误立即停止，不自动重试。
每轮训练1800秒、回放600秒上限，防休眠进程随批次退出。

每个新增seed进行45训练+21开发=66次生成，两seed新增132次。
同基座基线复用原42次，明确不重复算作本轮新增调用。
包括原实验共240次生成；三seed开发预测63条只对应21个开发Pair。
三个seed都必须达到原门槛：训练>=42/45且格式全合法，开发每类Recall>=0.75、
格式全合法、F1不低于Few-shot且正确数严格更多，才允许首次冻结测试。

## 新测试资产

`experiments/evidence_relation_classifier/v3_holdout/`：36条新合成Pair、12个家族、每类12条。
测试的是语义子任务，非原四分类PP-FT-T、非ProductPulse系统质量Case。
主题包括身份映射、析取、双签名合取、dry-run与提交、幂等标识、权限继承、
同一实体关联、计划与执行、权限撤销、产物来源、否定全称、未解决的权威来源冲突。

案例未用于训练、调Prompt或选seed。新数据在另外两个seed完成前冻结，
case顺序与标签位置以固定随机种子打乱；sample_id和Golden不进入模型消息。
推理入口不导入authoring catalog，全部输出落盘后评分器才读取Golden内容。
preflight校验文件、模型和环境哈希、三seed门禁、adapter哈希及回放完成标记，
未通过时在加载模型前失败。每次运行使用独占目录，禁止覆盖首次结果。

去重与复核：新旧ID与规范化命题/证据组合无完全重复；36条内部组合唯一。
与90条已知开发资产的最高规范化文本相似度为0.5672，低于预定0.85复核阈值。
每家族附新推理难点说明，但词面去重和家族命名不同不能证明语义独立。
标注是Codex编写与非盲复核，未获得真实独立人工复核；全部是合成数据。
测试集仍与训练共享基本逻辑技能，必须保留这个限制，不能包装成真实业务泛化验证。

## 测试协议与自动推进

只有三seed稳定性通过后执行：固定Few-shot及三个LoRA各36次，共144次本地生成。
模型、Prompt、64-token输出上限、argmax、关闭thinking、输入与评分器一致。
全部案例走语义路径；现有数值/元数据规则在该集覆盖为0，均abstain。
规则覆盖不足不能宣传成“LoRA打败强规则系统”。
首次测试门槛预先固定：每个LoRA Macro-F1>=0.80、每类Recall>=0.75、
格式合法36/36且F1不低于Few-shot。保留每个seed、每个家族、所有错误原始输出，
不依据首次测试结果改Prompt、改规则后重新声称独立测试成功。
本轮最多新增276次生成（重复132+测试144），含原批次共384次；付费API为0。

运行入口：

```sh
# 已执行prepare；禁止重复准备或覆盖已冻结目录
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 caffeinate -i .venv-ft/bin/python -u -m experiments.evidence_relation_classifier.v3_repeats run
# 另一个有时限监督器等待上述批次，不再启动训练
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 caffeinate -i .venv-ft/bin/python -u -m experiments.evidence_relation_classifier.v3_finish
```

监督器最多等待5400秒。工程失败、质量门禁失败或等待超时均记录并停止；
通过后子进程测试上限960秒（内部生成上限900秒）。不自动部署、集成或修改审批规则。
重复结果位于`outputs/v3-repeats-20261123/`；首次测试结果如获准运行，位于
`outputs/v3-heldout-20261123/`。`followup_report.json`明确记录是否真正执行测试。
没有完成标记不得称完成，启动训练不等于通过。

## 本轮验证和状态

已通过配置差异、失败门禁、资产漂移、重复/缺失记录、后续监督器测试。
测试命令：

```sh
.venv/bin/pytest tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check experiments/evidence_relation_classifier/v3_repeats.py experiments/evidence_relation_classifier/v3_holdout.py experiments/evidence_relation_classifier/v3_holdout_catalog.py experiments/evidence_relation_classifier/v3_finish.py tests/test_ft_v3*.py
git diff --check
```

本轮84项相关测试通过，Ruff、git diff --check及三个冻结Manifest/Plan的文件哈希复核通过。
结果与训练进度以实际日志为准，本文不预填模型通过率。
业务Runtime可选接入、校准后的低置信度回退和端到端集成测试仍为Planned。
即使冻结测试通过，也不能用未经校准的模型自报置信度直接控制审批。
无新增业务框架、付费调用或Git写操作，旧PP-H2与PP-FT-T/I不运行。

理解检查：三seed重复为什么不能扩大独立样本数？为何固定第一seed而不选最高分？
首次冻结测试失败后，为什么不能修改它再报告为首次成绩？

## 超时修复批次（2026-11-23）

原批次首seed达到日志中的174步后进入最终验证，在1800秒被父进程终止，
仅有adapter_config，没有最终safetensors；第二seed和冻结测试未启动。
旧batch/followup日志明确记录TimeoutExpired与engineering_failed，不是质量门禁失败。
原失败保留在`outputs/v3-repeats-20261123/`，不删除、不覆盖。

检查本机MLX-LM trainer实现发现：最后一次更新前执行验证；原save_every=180使得
验证超时发生时还没有保存权重。新入口为`v3_timeout_repair.py`，新目录为
`outputs/v3-repeats-timeout-repair-20261123/`。

- 每seed训练时限改为3600秒，给验证和保存留余量；推理上限仍600秒。
- save_every从180改为30，保留30/60/90/120/150/180步权重。
- 训练数据、Prompt、180更新、学习率、batch、rank、dropout、seed均不变。
- 同一seed重新从基座开始；原失败没有可用权重，不假装从174步继续。
- 中间文件只有adapter权重，不含完整优化器、随机状态与数据迭代器状态，不能宣称等价断点续训。
- 仅当训练正常退出且0000180_adapters.safetensors与最终adapters.safetensors哈希一致，才允许评估；
  不选中间checkpoint、不挑最高分seed、不隐藏失败耗时。
- 单个顺序执行器直接完成两seed与门禁后的首次测试，移除旧监督器5400秒等待上限对新批次的影响。
  三seed失败仍不测留出集；任何工程异常停止，新增失败另记，不自动无限重试。

已启动：

```sh
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 caffeinate -i .venv-ft/bin/python -u -m experiments.evidence_relation_classifier.v3_timeout_repair run
```

检查新目录pipeline.jsonl、batch.jsonl、每seed日志、report.json及followup_report.json，
不要把旧失败目录的状态当作新进度。两seed各最多60分钟训练，另有回放与测试时间，
这是硬上限而非完成时间承诺。当前已启动，尚无新模型质量结论。

配置差异、180步权重门禁和超时无自动重试测试已加入：
87项微调相关测试通过，新增脚本和测试Ruff通过，git diff --check通过。
原冻结案例、模型质量门槛和历史记录未改，冻结文件哈希复核通过。无付费API或Git写操作。
