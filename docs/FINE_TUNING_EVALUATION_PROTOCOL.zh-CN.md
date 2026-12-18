# ProductPulse 证据关系分类 LoRA 实验协议（v0.1）

## 1. 目标与非目标

> 最终开发决策（2026-11-20）：[限时收尾诊断](FINE_TUNING_STOP_LOSS_DIAGNOSTIC.zh-CN.md)
> 四组均未通过前瞻四类筛查。进一步调参、三种子、冻结模型测试和Runtime集成均Deferred。
> 此筛查不追认成历史门槛；原有训练与评测结果全部保留，不再自动启动长训练。

> 2026-11-20 状态更新：下文 0.6B 配置和 epoch3 是历史 v0.1，不是当前晋级候选。
> 后续 1.7B v1/v2/v3 均未同时通过原 Dev 与 Hard Dev 门槛。正式模型评估统一使用
> `productpulse_ft.predict_mlx` 的逐条落盘、独占输出与哈希 Manifest；旧 PyTorch 入口仅供开发。
> 两个入口目前均在读取 PP-FT-T/PP-FT-I 或加载模型前阻断这两个切分。
> 当前仅开展 `limitations_ablation_plan.json` 预先声明的开发消融，不训练、不开放冻结测试。
> 三随机种子指三个独立训练过程；warm-start 的多个 checkpoint 或重复确定性推理不算三个种子。
> 通过开发门槛后，仍须实现并验证候选冻结审批入口，才能解除测试阻断。

本实验验证一个窄问题：小参数开源指令模型经过 LoRA 监督微调后，能否比确定性规则和同一基础
模型的 Few-shot Prompt 更稳定地判断“单条证据相对于单个假设”的关系。

输出标签为 `support`、`contradict`、`scope_gap`、`irrelevant`。其中 `irrelevant` 仅属于本实验，
不会静默修改现有 Runtime 的三类引用角色契约。分类器只提供建议，不负责审批、数据库写入、
Evidence ID 合法性、HITL 或最终因果结论。

本实验不使用 PP-H2 的 Case、Golden、Seed、Prompt 或结果；PP-H2 保持冻结且不运行。

## 2. 数据隔离

- `PP-FT-D/train`：64 个场景家族、768 个 Pair，用于 LoRA SFT；
- `PP-FT-D/dev`：16 个场景家族、192 个 Pair，用于超参数、阈值和错误分析；
- `PP-FT-T/test`：24 个场景家族、288 个 Pair，冻结后只允许一次正式比较；
- `PP-FT-I/integration`：12 个场景家族、144 个 Pair，只在分类器通过晋级门禁后用于 Runtime 集成。

每个切分四类平衡；场景家族、产品功能域和表述模板跨切分隔离。数据均为合成数据，不能包装为
真实企业标注。模型输入只包含假设、证据和允许标签；`label` 与 `rationale_code` 只供训练器或
Evaluator 使用。

Manifest 冻结数据文件与生成器哈希。PP-FT-T 一旦用于正式模型比较，后续错误只能转入新的开发
回归，不能修改 PP-FT-T 后重新包装成绩。

## 3. 对照与训练配置

三组主比较使用相同 PP-FT-T 输入与输出标签：

1. `deterministic_rule_v0.1`；
2. 固定基础模型 + 固定 Few-shot Prompt；
3. 同一基础模型 + LoRA SFT Adapter。

首选的 1.7B 固定 Revision 在 Apple M4、16GB 统一内存上的单优化步骤约 117.9 秒，触发预设回退
条件。开发候选因此冻结为 `Qwen/Qwen3-0.6B` revision
`c1899de289a04d12100db370d81485cdf75e47ca`，使用 MLX-LM 4-bit QLoRA、Rank 16、有效 batch 16、
最大长度 512。1.7B、PyTorch MPS、MLX BF16 与 batch 8 OOM 的失败均保留在开发报告中。

基础模型、Revision、Tokenizer、LoRA Rank/Alpha、随机种子、Epoch、学习率及依赖版本必须进入
训练元数据。不得根据 PP-FT-T 结果选择模型或继续调参。

## 4. 指标与晋级门禁

分别报告：

- Macro-F1 与四类 Precision / Recall / F1；
- 混淆矩阵，重点检查 `support ↔ contradict` 和 `support ↔ scope_gap`；
- JSON 合法率、拒绝/Abstain 比例及 Coverage；
- P50/P95 延迟、峰值内存、训练时间和本地/云成本；
- 至少三个随机种子的均值、离散度；条件允许时提供 Bootstrap 置信区间。

晋级到可选 Runtime 分类器要求：

1. LoRA 的 Macro-F1 高于规则和同模型 Few-shot；
2. `contradict` 与 `scope_gap` Recall 均不低于 `0.85`；
3. JSON 合法率不低于 `0.99`；
4. 低置信度或非法输出可以 Fail Closed；
5. 分类器故障不会绕过现有确定性治理。

门槛未通过时保留实验结论，不接入 Runtime，也不把“完成训练”写成“提升系统效果”。

## 5. 当前状态

- 数据契约、四个切分、Manifest、泄漏校验、规则基线、指标器和 LoRA/Predict 脚手架：
  `Implemented / Offline Verified`；
- PP-FT-T 规则基线：Macro-F1 `0.6667`，`contradict` Recall `0.0`；该结果说明固定关键词规则无法
  泛化到未见表述，但不是 LoRA 成绩；
- 固定 Revision 模型下载、Few-shot dev、QLoRA 训练、checkpoint 比较与失败修复：`Verified`；
- 最佳开发候选为 epoch3：Macro-F1 `0.8576`、JSON 合法率 `1.0`、`scope_gap` Recall `0.9375`，
  但 `contradict` Recall `0.5625`，未通过 `0.85` 晋级门禁；
- 三随机种子、LoRA 的 PP-FT-T 正式冻结测试及 Runtime 集成：`Deferred`；
- PP-FT-T 的确定性规则基线已保存；本轮未对 PP-FT-T 执行基础模型或 Adapter 推理；
- 独立 Python 3.13、PyTorch MPS 与 MLX Metal 训练环境：`Verified`；
- 真实模型调用或付费 API：`0`。

## 6. 可复现命令

```bash
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.validate
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.rule_baseline --split test
.venv/bin/pytest -q tests/test_evidence_relation_classifier_experiment.py
.venv-ft/bin/python experiments/evidence_relation_classifier/download_model.py
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.export_mlx \
  --output-dir experiments/evidence_relation_classifier/outputs/mlx-data
```

训练使用独立 `.venv-ft`，不得污染 PP-H2 的冻结 Python 环境。模型权重和 Adapter 保持本地忽略，
只提交配置、代码、指标与可复核元数据。
