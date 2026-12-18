# 训练侧 limitations 单因素实验

> 更新：v3重跑已完整完成两臂训练、576次开发预测和评分；全部7个完成标记、条数和哈希
> 核验通过。去提示候选依然未通过关键Recall门槛。结果与后续工作见
> [错误归因和后续门禁](FINE_TUNING_NEXT_GATES.zh-CN.md)。下方启动时状态保留为历史记录。

## 研究问题

上一轮只在推理时移除 limitations，发现输入敏感性，但无法回答模型能否通过去提示训练改善。
本轮比较同一 v1 adapter 的两个续训分支：一方保留该字段，一方移除该字段。
两个分支最终均在无 limitations 的相同 Dev/Hard Dev 输入上评估。

这是一个配对种子的短程适应实验；起始 v1 已接触过含提示的训练数据，因此不能称为从基础模型开始
的无提示训练，也不能宣称消除了历史捷径。它只检验这一轮去提示续训的边际作用。

## 冻结设计

- 固定本地 Qwen3-1.7B MLX 4-bit 基座与 v1 adapter，权重与 tokenizer 哈希进入 plan。
- 原有 256 条类别平衡回放 + 128 条 D4 训练改写，共 384 Pair，保持旧家族分布。
  本轮不同时引入家族均衡回放，避免多个变化无法归因。
- 两臂分别初始化新的 AdamW，随机种子均为 20261120，学习率 2e-5。
- Rank 8、scale 2、dropout 0.05、batch 4、梯度累计 4；96 微批次即 24 优化器更新，恰好一轮。
- MLX 默认长度排序会因字段删除改变分组，本实验显式绑定共用 batch iterator：
  样本 ID 顺序一致、每个批次 padding 宽度一致、超过512直接失败，无静默截断。
- 无提示验证集一致，只记录 loss，不选中间 checkpoint。两个最终 checkpoint 各评测
  Dev 192 + Hard Dev 96，共576次本地分类生成。
- 单臂训练3600秒上限；独占 Journal、逐批次落盘、完成标记、权重输出哈希。

本轮两个分支的控制条件与历史 v2 不完全一致（种子和批次安排不同），只能直接比较本轮两臂。
不得用新结果与历史 v2 的差值宣称字段处理的独立贡献。

## 资产与验证入口

- `experiments/evidence_relation_classifier/train_field_ablation.py`：生成数据、冻结计划与受限训练；
- `experiments/evidence_relation_classifier/score_train_field_ablation.py`：验证数据差异、执行批次和结果；
- `experiments/evidence_relation_classifier/outputs/train-field-ablation-20261120-v2/`：
  plan、evaluation_plan、两臂数据、原始日志、逐批次Journal、adapter和预测；
- `tests/test_ft_training_ablation.py`：共用顺序、完整覆盖、成对尺寸和截断拒绝。

准备阶段曾发现 Python 默认参数会保留原 iterator 的绑定，仅替换模块属性不足以生效。
已在真正训练开始前改为显式传入 iterator，旧准备计划保留在不带 `-v2` 的目录，未运行训练。
最终还需逐批核对 Journal 与冻结 schedule，不能只凭代码存在就声称顺序相同。

```bash
HF_HUB_OFFLINE=1 .venv-ft/bin/python -m \
  experiments.evidence_relation_classifier.score_train_field_ablation --audit-exports-only
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 \
  .venv-ft/bin/python -u -m experiments.evidence_relation_classifier.train_field_ablation \
  run --profile keep
# 另一臂为 --profile remove；旧输出不允许覆盖。
.venv/bin/pytest -q tests/test_ft_training_ablation.py tests/test_ft_credibility_audit.py \
  tests/test_ft_run_record.py tests/test_evidence_relation_classifier_experiment.py
```

## 出口条件

如任一开发集 contradict/scope_gap Recall 小于0.85或JSON合法率小于0.99，不进入冻结测试。
即使本轮通过，还需同输入规则/Few-shot对照和至少三个独立训练种子，不能把两个分支当两个独立重复。
不根据PP-FT-T选择模型，不执行PP-FT-I或PP-H2；不进行付费API或Git写操作。

## 重跑状态（2026-11-20）

第一份实际训练目录 `train-field-ablation-20261120-v2` 的 keep 分支中断，Journal 有88条
（包含训练前验证与40个已发出的训练批次），没有 completed 标记或最终权重；remove 未启动。
进程检查确认训练进程已不存在，不能确定中断原因，不能把已发出的批次数当作已完成更新数。
所有原始记录保留，不续接缺失的优化器状态。

在新目录 `train-field-ablation-20261120-v3` 从同一预定起点重跑，未改变学习率、种子、
训练数据或评价输入。`run_train_field_batch.py` 使用独立后台进程串行执行两臂训练、
四组开发推理与配对评分，每一步记录开始/退出状态，失败停止，不自动重试覆盖。
训练每臂最多3600秒，预测每组最多1800秒；后台进程不能保证电脑休眠或系统重启后继续运行。

当前状态 `In Progress`，实际已进入 keep 分支训练前验证，没有新质量成绩。
专项 `23 passed`，相关代码 Ruff 与 `git diff --check` 通过。本轮没有重新运行已知被数据库
连接和PP-H2冻结检查阻断的全量测试，不能报告全量通过。

进度入口为新目录下 `batch.jsonl`、`log-train-keep.txt`、`log-train-remove.txt`；
完成后必须同时检查 `batch.jsonl.run/completed.json` 与 `paired-report.json`，
不能仅凭后台进程启动就宣称实验完成。下一轮先读取这些文件，禁止重复启动同一批次。
