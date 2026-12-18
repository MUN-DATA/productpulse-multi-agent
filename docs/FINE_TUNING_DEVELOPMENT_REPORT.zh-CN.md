# ProductPulse 证据关系分类微调开发报告

日期：2026-11-17

状态：`Implemented`（实验链路）；`Deferred`（冻结测试与 Runtime 集成）

## 1. 研究问题与边界

本实验验证小模型能否将假设与单条证据分类为 `support`、`contradict`、`scope_gap` 或
`irrelevant`。分类器只提供建议，不拥有审批、写入或最终证据角色决定权。

训练与开发只使用合成的 `PP-FT-D`。`PP-H2` 未被读取、修改或运行。`PP-FT-T` 的确定性规则
基线此前已保存，但本轮没有对 `PP-FT-T` 执行基础模型或 Adapter 推理，也没有依据其结果调参。

## 2. 数据与实现

- Train：64 个场景家族、768 Pair，四类各 192；
- Dev：16 个隔离场景家族、192 Pair，四类各 48；
- Test：24 个冻结场景家族、288 Pair，本轮无模型运行；
- Integration：12 个隔离场景家族、144 Pair，仅在晋级后使用；
- 模型：`Qwen/Qwen3-0.6B`，revision `c1899de289a04d12100db370d81485cdf75e47ca`；
- 方法：MLX-LM 4-bit QLoRA，Rank 16，Scale 2，Dropout 0.05，有效 batch 16；
- 硬件：Apple M4、16GB 统一内存；峰值约 7.37GB；
- 可训练参数：约 10.1M，占 596M 基座参数的 1.69%。

1.7B PyTorch MPS 方案因单优化步骤约 117.9 秒被预设回退条件淘汰。0.6B PyTorch MPS
可运行，但单步仍约 32 秒；最终选用 Apple 原生 MLX-LM。系统 Anaconda 的 MPICH 与 MLX 的
OpenMPI 探测冲突，通过仅对训练进程设置 `MLX_MPI_LIBNAME` 禁用单机不需要的 MPI 探测，未修改
系统 Anaconda。

## 3. PP-FT-D/dev 结果

| 方案 | Macro-F1 | JSON 合法率 | contradict Recall | scope_gap Recall |
|---|---:|---:|---:|---:|
| Few-shot 基础模型 v1 | 0.2488 | 1.0000 | 0.0000 | 0.0000 |
| QLoRA epoch1 | 0.2887 | 1.0000 | 0.0000 | 0.0000 |
| QLoRA epoch2 | 0.7382 | 1.0000 | 0.4167 | 0.6667 |
| QLoRA epoch3（最佳开发候选） | **0.8576** | **1.0000** | **0.5625** | **0.9375** |
| 边界说明修复 + 追加 epoch（失败） | 0.7607 | 1.0000 | 1.0000 | 0.7500 |

规则基线已在冻结 PP-FT-T 上保存 Macro-F1 `0.6667`，但该数字与上表的 Dev 指标不是同一分母，
不得直接包装成模型间正式比较。

最佳开发候选把 Macro-F1 从 Few-shot 的 `0.2488` 提升到 `0.8576`，但 `contradict` Recall 只有
`0.5625`，未达到预设的 `0.85` 安全门槛。错误主要是把“同一目标人群中的替代上游机制”错判为
`scope_gap`。边界说明修复虽然把 `contradict` Recall 推至 1.0，却损害 `scope_gap` 与 `irrelevant`，
且 dev loss 从 0.023 恶化至 0.113，因此被拒绝。

## 4. 决策

- 不运行 LoRA 的 PP-FT-T 正式测试；
- 不把当前 Adapter 接入 Evidence Reviewer 或 Runtime；
- 不声称微调已经达到系统收益；
- 保留最佳、失败和 OOM 产物及原始输出；
- 下一轮若继续，应扩展 `PP-FT-D` 中“替代机制 vs 范围缺口”的成对难例，再建立新的开发版本，
  而不是继续追加 epoch 或放宽门槛。

## 5. PP-FT-D v0.2 成对难例实验

根据 v0.1 错误分析，新增了 32 个 hard-train 家族（256 Pair）与 12 个隔离 hard-dev 家族
（96 Pair），集中覆盖以下相邻边界：

- 同一目标范围内的替代上游机制：`contradict`；
- 相同上游机制但平台或人群不匹配：`scope_gap`；
- 精确范围内指标稳定：`contradict`；
- 聚合指标缺少目标分群：`scope_gap`。

新增家族与原 PP-FT-D 家族、规范化 Pair 均无重复；构造和训练过程未读取 `PP-FT-T` 或
`PP-H2`。v0.2 将原 Train 与 hard-train 合并为 1,024 Pair，将原 Dev 与 hard-dev 合并为
288 Pair。模型、Prompt、LoRA 参数、学习率与有效 batch 均保持不变，最多训练三轮。

| checkpoint | 原 Dev Macro-F1 | 原 Dev contradict | 原 Dev scope_gap | Hard Dev Macro-F1 | Hard contradict | Hard scope_gap |
|---|---:|---:|---:|---:|---:|---:|
| v0.2 epoch1 | 0.3384 | 0.6667 | 0.0000 | 0.2030 | 0.7917 | 0.0000 |
| v0.2 epoch2 | **0.4276** | 0.1042 | 0.2083 | 0.2992 | 0.5000 | 0.0000 |
| v0.2 epoch3 | 0.3644 | 0.0000 | 0.3333 | **0.4583** | 0.5000 | 0.0000 |

所有输出的 JSON 合法率均为 1.0。第 3 轮训练 loss 降至 `0.005`，但合并 Dev loss 升至
`0.170`，且原 Dev 的 `contradict` Recall 降为 0，构成明确过拟合证据。三轮中没有一个 checkpoint
同时满足 `contradict >= 0.85` 与 `scope_gap >= 0.85`，因此 v0.2 也被拒绝，不进入 PP-FT-T。

本次结果说明，仅增加模板化难例并维持原超参数不足以学会相邻语义边界。后续若继续，不应再追加
epoch；应先进行标签与文本多样性审计，减少每个家族内固定位置/措辞捷径，并比较更低学习率、
类别或困难样本加权等开发实验。以上改动仍只能使用新的开发数据，不能读取冻结测试集选方案。

## 6. 当前可以如实表达的成果

可以说明已建立独立合成训练/开发/测试/集成数据契约、完成 Apple Silicon QLoRA 工程链路、对比
Few-shot 与多个 checkpoint，并通过安全类 Recall 门禁拒绝未达标模型。不能写“微调模型已上线”或
“微调显著提升 ProductPulse 系统效果”。

## 7. 1.7B 容量升级与最终开发结论

0.6B 多轮开发实验未通过边界门槛后，将本地已有的 `Qwen3-1.7B` 固定 revision 权重转换为
MLX 4-bit（约 4.5 bit/weight），未下载新模型、未调用付费 API。Rank 8 LoRA 训练约 8.7M 参数，
占 1.72B 基座的 0.507%，Apple M4 16GB 峰值统一内存约 11.45GB。

| 1.7B 方案 | 原 Dev Macro-F1 | 原 Dev contradict | 原 Dev scope_gap | Hard Dev Macro-F1 | Hard contradict | Hard scope_gap |
|---|---:|---:|---:|---:|---:|---:|
| Few-shot 基座 | 0.6171 | 0.0000 | 0.9792 | — | — | — |
| v1：512 条课程集 | 0.8730 | **0.8750** | 1.0000 | 0.7153 | 0.5000 | 1.0000 |
| boundary-v2 Prompt 消融（拒绝） | — | — | — | 0.4414 | 0.3333 | 1.0000 |
| v2：机制失败/稳定指标窄修复 | **0.9845** | **1.0000** | 1.0000 | 0.7489 | 0.5000 | 1.0000 |
| v3：替代机制/无关流最终修复 | 0.9159 | 0.7917 | 1.0000 | **0.8128** | **0.7917** | 1.0000 |

所有方案的 JSON 合法率均为 1.0。v2 在原 Dev 上表现最好，但 hard-dev 的 contradict Recall 只有
0.50；v3 将 hard-dev contradict 提升至 0.7917，同时把原 Dev contradict 降至同样的 0.7917。
两者都未达到预设的 0.85 门槛，因此没有选中 checkpoint，也没有运行 PP-FT-T。

本轮还验证了两个重要工程结论：

- 1.7B MLX 4-bit 将早期 PyTorch BF16 单优化步约 117.9 秒的不可重复路线，变为可在 16GB M4
  上完成的本地 QLoRA；
- 1.7B 候选的 scope Recall 达到门槛，但仍有 `support` 与 `contradict` 混淆。
  同时改变过训练数据和学习率，不能把结果归因于参数量升级，也不能据此证明四分类架构有缺陷。

继续依据同一 hard-dev 反复优化会提高开发集过拟合风险，现已停止窄模板追加。
两阶段任务分解只是候选方案，尚无对照证据支持。下一步先检查输入、监督区间与回放覆盖，
进行预先声明的单因素消融，再判断是否值得改变训练策略。
