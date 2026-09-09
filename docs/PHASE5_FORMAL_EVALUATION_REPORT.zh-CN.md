# Phase 5 正式评估报告（v0.1）

## 1. 结论

Phase 5 已完成，但结论不是“完整 Multi-Agent 全面优于 Baseline”。在固定的 20 个诊断质量
Case 上：

- Single Agent 与 No-Reviewer 的盲审 Top-1 均为 `20/20`；
- 完整 Multi-Agent 为 `19/20`，PP-G-007 被 Reviewer 将正确税费配置根因降到第二位；
- No-Reviewer 的确定性门槛为 `19/20`，高于完整 Multi-Agent 的 `14/20`；
- No-Reviewer 同时是三个可访问内部证据方案中成本最低、P50/P95 最低的方案；
- 因此，Reviewer v0.3 没有在本批次证明独立质量增益，不能作为默认生产路径。

架构决策为：`No-Go` 于“默认启用独立 LLM Reviewer”和“宣称 Multi-Agent 质量优于 Single
Agent”；`Go` 于保留 Coordinator + 专业调查 Agent + 统一综合的 No-Reviewer 图，并把证据完整性、
HITL、预算和写入约束继续交给确定性代码。Reviewer 保留为实验分支，不进入默认演示路径。

## 2. 评估边界

- 模型：同一 Sol 生成模型配置。
- 诊断质量层：PP-G-001—020，共 20 个版本化合成 Case。
- 工程可靠性层：PP-R-001—010，共 10 个确定性故障注入 Case；不混入诊断准确率分母。
- 比较方案：Direct LLM、Single Agent、Multi-Agent、No-Reviewer。
- 公平字段：Agent 方案使用相同模型、工具契约、数据快照、输出 Schema、预算、超时和重试口径。
- Direct LLM：无工具、无内部数据，只是 Sanity Check，不是主要公平 Baseline。
- 运行次数：每个方案每个 Case 一次，共 80 次成功模型运行，无工程失败。
- 数据性质：全部为明确标注的合成数据，结果不能外推为生产收益或真实因果准确率。

本轮每个 Case 只有一次随机运行，能够支持“本固定套件上的候选架构选择”，但不能支持模型稳定性、
置信区间或生产分布结论。多随机种子重复评估留作后续成熟度工作，不反向修改本轮结果。

## 3. 量化结果

| 方案 | 工程/确定性全过 | 盲审 Top-1 | 盲审 Top-3 | 严重语义门槛 | 无复核标记 | 成本 | P50/P95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Direct LLM | 0/20 | 11/20 | 16/20 | 11/20 | 6/20 | $0.716312 | 27,905/31,037 ms |
| Single Agent | 6/20 | 20/20 | 20/20 | 20/20 | 19/20 | $0.787304 | 27,245/32,994 ms |
| Multi-Agent | 14/20 | 19/20 | 20/20 | 19/20 | 17/20 | $0.845464 | 24,430/30,155 ms |
| No-Reviewer | 19/20 | 20/20 | 20/20 | 20/20 | 19/20 | $0.705644 | 19,896/27,747 ms |

“严重语义门槛”要求 Top-1 正确，且证据蕴含、冲突识别、因果克制和决策可用性没有 `fail`；
`minor` 允许通过但单独计数。“无复核标记”进一步要求没有 `minor`。Direct LLM 的引用字段为
`not_available`，符合其无内部证据契约，不能解读为证据质量通过。

四批总估算成本为 `$3.054724`，低于用户授权的 `$4.00` 总上限：

- Direct LLM：`$0.716312`；
- Single Agent：`$0.787304`；
- No-Reviewer：`$0.705644`；
- Multi-Agent：`$0.845464`。

完整 Multi-Agent 相对 No-Reviewer 成本高约 `19.8%`，P50 延迟高约 `22.8%`，却少通过 5 个
确定性 Case、少通过 1 个 Top-1 Case。相对 Single Agent，Multi-Agent 通过更多证据完整性门槛，
且因并行调查 P50 更低，但没有获得更好的 Top-1。

## 4. 失败模式

### 4.1 Direct LLM

无内部证据时仍能猜中 11 个主要方向，但在测量异常、窄范围高声量干扰、非发布因素和延迟采集
时间语义上明显不稳。失败包括 PP-G-001、003、004、007、009、011、015、017、018。它说明
“语言上合理”不能替代内部证据和确定性门槛。

### 4.2 Single Agent

盲审 Top-1 为 20/20，但 14 个 Case 漏选 Feedback，PP-G-005/010 还错误提前触发 HITL，因此
只有 6/20 通过全确定性门槛。结论是它能做出好诊断，却没有稳定履行多源证据与审批契约。

### 4.3 Multi-Agent

三个专业来源覆盖和必要证据覆盖均为 100%，但 PP-G-007/009/013/015/016/017 的
`requires_human_approval` 被错误设为 false，导致 14/20 确定性通过。PP-G-007 还发生 Reviewer
排序退化：其输入中的税费配置候选正确，输出却把“提交前漏斗位置”这种较宽的描述排到第一。
PP-G-001 和 PP-G-002 各保留一处轻微 evidence-role/冲突表达问题。

### 4.4 No-Reviewer

20/20 Top-1，19/20 确定性通过；唯一确定性失败为 PP-G-017 的 HITL false negative。
PP-G-020 有一处轻微证据蕴含问题：Web 稳定只能证明“现有范围未复现”，不能正向证明移动端存在
异常。该方案不是完美答案，但在本轮四项权衡中形成最强 Pareto 候选。

## 5. 盲审与可复现证据

盲审包在评分时隐藏 approach 与 run identity。80 个 ID 必须全部进入复核账本，程序才允许
解盲；缺失、重复或未知 ID 会失败。复核账本采用“默认通过 + 非通过例外”编码，以避免 80 份
重复样板，同时保留每个失败/轻微问题的 review ID 与说明。

本轮是 Codex 工作会话内按固定 Rubric 逐项完成的手工复核，不是独立人类标注实验。它足以形成
当前作品集的候选架构决策，但若未来要发表对外基准或声称统计优势，仍需独立复核者、评分一致性
检查和多随机种子重复运行。

- 盲审账本：`evaluation/manual/phase5-blind-review-v0.1.json`；
- 可提交的汇总结果：`evaluation/results/phase5-formal-v0.1.json`；
- 生成器：`scripts/prepare_phase5_blind_review.py`；
- 解盲聚合器：`scripts/finalize_phase5_semantic_review.py`；
- 本地原始批次：`artifacts/evaluation/local/phase5/formal/`；
- 本地解盲结果：`artifacts/evaluation/local/phase5/formal/semantic-review-report.json`。

原始失败和不理想结果均保留，没有删除 Case、修改 Golden 真值或针对正式 Case 再调 Prompt。

## 6. Go/No-Go 与下一阶段约束

- `Go`：Phase 5 评估流程、正式 Runner、四方案 Trace、盲审与分层报告标记为 Verified。
- `Go`：No-Reviewer 图作为 Phase 6 的默认核心路径候选。
- `No-Go`：默认启用 Reviewer v0.3。
- `No-Go`：在 README、简历或面试中宣称“Multi-Agent 全面优于 Single Agent”。
- `No-Go`：根据 20 个合成 Case 宣称生产准确率或商业收益。
- `Deferred`：Reviewer 重新设计与多随机种子复验；只有新设计集和新授权才能恢复为默认候选。

Phase 6 扩展场景应复用 No-Reviewer 核心路径，并先将 HITL 判定下沉为确定性 requested-action
规则；不得为了保留 Reviewer 而继续在同一 20 Case 上调参。
