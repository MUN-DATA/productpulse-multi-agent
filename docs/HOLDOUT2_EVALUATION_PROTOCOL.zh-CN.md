# PP-H2 第二代独立留出集与重复对照评估协议（v0.2）

## 1. 当前状态与研究问题

本协议评估 `deterministic-approval-v0.2` 与证据角色治理后的 ProductPulse。第一阶段已经建立
36 个全新多源合成 Case、可重建 Seed、Evaluator-only Golden、冻结 Manifest、Runner、分阶段
Evaluator、零费用 Mock 审计和盲审 Packet 模板；真实 Sol 批次仍为 `Not Authorized / Not Run`。

本轮只比较：

- `single_agent`：相同证据工具与最终 Schema；证据角色违规时 fail closed；
- 默认 `no_reviewer`：Coordinator、三类专业调查与单次综合；证据角色违规由确定性治理层修正并审计。

Direct LLM 不进入主比较，Reviewer 没有新的研究问题，也不进入本轮付费范围。PP-H-001—008
已经参与问题发现，原 48 次输出、`23/24`、`4/24`、Packet、Ledger 和报告均保持只读。

## 2. Case 覆盖与独立性

PP-H2 使用 `PP-H2-001—036`，不是在 PP-H 上改编号或换平台。每个主类别都引入独立的推理难点：

- 6 条三源共同支持；
- 6 条竞争假设与证据冲突；
- 5 条必要范围缺失、部分来源或证据不足；
- 5 条 `support / contradict / scope_gap` 边界；
- 4 条时间接近但不支持因果；
- 4 条聚合指标掩盖分群异常；
- 3 条埋点、测量或采集延迟异常；
- 3 条实验完整性、阻断缺口与 HITL 边界。

“每个 Case 都有三源记录”与“必要来源缺失”采用不同字段表达：数据库始终包含行为、反馈和变更
记录；`source_availability=missing_required_scope` 表示目标范围内的必要内容缺失，现有记录只能充当
`scope_gap`，不能被误当作目标范围的正向证据。

防泄漏门禁同时检查：

1. PP-G、PP-H、PP-O、PP-L、PP-R 和测试 ID；
2. 标题与问题文本的规范化精确重复；
3. 标题近似重复；
4. `reasoning_signature` 的近似同构；
5. Runtime Investigation、Golden、Manifest 和 Snapshot 三方一致。

任何 Case 一旦参与问题修复，就从独立留出身份转为回归 Case；修复后的再次评估必须建立新套件，
不得覆盖 PP-H2 首次结果。

## 3. 完整数据契约

冻结 Manifest 位于 `evaluation/suites/holdout-v0.2.json`。每个 Case 包含：

- 稳定 ID、版本、主类别、次级标签与推理签名；
- 完整 `InvestigationTask`、`task_kind`、`requested_action`、时间窗和目标范围；
- 两个可重建行为规格及 observed/comparison 计数、过滤条件、范围、采集时间和限制；
- 两条带原始 ID、事件时间、采集时间、版本、平台、地区和限制的合成反馈；
- 两条发布、配置或事故记录及生效时间、采集时间、曝光范围和回滚属性；
- 必要来源、来源可用性、必要 Evidence ID、Top-1/Top-3 可接受假设；
- 全部 Evidence ID 的 `support / contradict / scope_gap` 真值；
- 冲突、信息缺口、阻断缺口、实验必填字段和 HITL 真值；
- 因果克制禁用表述与决策可用性复核锚点。

`evaluation.holdout2_truth` 只授权 `productpulse_evaluator`。Runtime Reader 不能访问 evaluation
Schema，Evaluator 不能访问 runtime Schema。工具、Prompt、Trace 和 Agent State 都不读取 Manifest
中的 Golden 部分。

## 4. 可重建数据规模

- 36 个 Investigation；
- 72 个行为分析规格与 72 个期望复算记录；
- 65,904 条事件级行为数据；
- 72 条原始反馈；
- 72 条变更/事故记录；
- 36 条基础 Golden；
- 108 条可接受 Top-3 假设；
- 216 条 Evidence 真值，其中角色真值另存在 evaluator-only 扩展表。

Seed 使用稳定 ID，统一入口是 `sql/seeds/holdout2_001_036.sql`；SQL 校验是
`sql/validation/validate_holdout2.sql`。

## 5. 公平性与治理归因

两个方案冻结相同的模型、reasoning effort、36 个 Snapshot、证据工具、可见证据、最终
`DiagnosisReport` Schema、单次预算、超时、最大步骤、重试和三次重复次数。Prompt 的内部职责
允许不同，但不能包含 Golden。

证据角色策略本身不相同，因此报告必须拆分三层：

1. `raw_model_output`：模型原始结构化结果；
2. `pre_governance_output`：进入确定性门禁前的可比较结果；
3. `governed_final_output`：自动修正或 fail closed 后可发布的结果。

No-Reviewer 的自动修正收益只计入“确定性治理贡献”；Single Agent 与 No-Reviewer 最终结果之差
同时包含编排和治理策略，不能直接命名为“多 Agent 架构收益”。多 Agent 编排贡献主要通过三源
路由稳定性、专业 Agent 调用、证据覆盖、成本与延迟解释；治理贡献通过同一输出的治理前后差异解释。

## 6. 运行数、调用数与预算口径

- 独立 Case：36；
- 每方案 Case-run：`36 × 3 = 108`；
- 总工作流 Case-run：`36 × 2 × 3 = 216`；
- Single Agent 基础模型调用：每次选工具与诊断各一次，共 216；
- No-Reviewer 基础模型调用：每次综合一次，共 108；
- 基础底层模型调用合计：324；
- `max_attempts=2` 下底层请求次数硬上限：648；
- No-Reviewer 专业 Agent 调用：每次三个来源，共 324；Single Agent 不计专业 Agent 调用；
- 两方案工具调用合计：648。

模型调用必须以 Provider 实际 attempt 计数，不能拿 216 个工作流运行数代替。失败响应只要已产生
usage，也要进入 Token 与成本分母。

按 PP-H v0.1 的 24 次/方案实测 Token 线性外推，预计约 376,766 输入 Token、309,123 输出
Token。2026-09-15 冻结的 Sol 单价为输入 `$4/1M`、输出 `$20/1M`，经验估算总费用
`$7.689524`。价格依据为 [OpenAI GPT-5.6 Sol 官方模型页](https://developers.openai.com/api/docs/models/gpt-5.6-sol)。

建议后续授权硬上限：Single Agent `$5.10`、No-Reviewer `$4.60`、总上限 `$9.70`。这是带余量的
熔断上限，不是承诺支出。实际执行前仍需用户明确授权，并确保本地
`PRODUCTPULSE_MAX_COST_USD` 不低于方案上限。

## 7. 指标分层

质量层分别报告确定性门禁、必要来源/证据覆盖、HITL、证据角色、Top-1/Top-3、因果克制、
决策可用性、按类别结果和三次重复一致率。工程层单独报告调用失败、超时、重试和预算熔断；故障
注入 Case 不进入质量准确率。语义层使用匿名 Packet；如果仍由 Codex 辅助复核，必须写明不是独立
人工盲审。

结构一致率使用状态、HITL、引用角色和规范化假设的三次重复签名；Top-1/Top-3 语义一致率只能在
复核后计算，不能用字符串完全相等冒充。

## 8. 付费执行门禁与命令

Runner 在创建付费 Client 之前依次验证冻结哈希、防泄漏、显式授权引用、金额、数据库名、36 个
Investigation、Golden、扩展真值、Snapshot、三源路由和全部 Evidence ID。任一失败整批停止。

未授权的只读预检命令：

```bash
.venv/bin/python scripts/run_holdout2_batch.py \
  --approach single_agent \
  --approach-max-cost-usd 5.10 \
  --total-max-cost-usd 9.70
```

获得明确授权后，Single Agent 正式批次命令为：

```bash
.venv/bin/python scripts/run_holdout2_batch.py --execute \
  --authorization-reference '<user-authorization-id>' \
  --approach single_agent \
  --approach-max-cost-usd 5.10 \
  --total-max-cost-usd 9.70
```

No-Reviewer 批次必须把第一批 `batch_budget_accounted_usd`（包含未知usage的保守预留）填入
`--initial-total-spent-usd`；两个方案必须串行，不能并发共享同一总额度：

```bash
.venv/bin/python scripts/run_holdout2_batch.py --execute \
  --authorization-reference '<user-authorization-id>' \
  --approach no_reviewer \
  --approach-max-cost-usd 4.60 \
  --total-max-cost-usd 9.70 \
  --initial-total-spent-usd '<single-agent-budget-accounted-cost>'
```

正式开始后不得修改 PP-H2 的数据、Prompt、规则、Schema、预算、评分器或哈希；所有首次成功、
失败、治理拒绝和 usage 记录都必须保留。

## 9. 2026-09-18 可信度检查后的执行口径

初次检查发现五项计数、评分或公平性缺陷，修复与验证详见
[可信度检查报告](HOLDOUT2_READINESS_AUDIT.zh-CN.md)，不是模型质量调参。

- 仅补充顶层执行契约：单次成本`$0.50`、Provider超时75秒、输出上限2600、SDK重试关闭。
  Case、Seed、Golden、Prompt及业务治理规则保持不变。
- 锁文件覆盖106个代码/数据/配置文件，并验证Python及完整依赖版本。
- 原始模型结果包括原始Provider文本和完整结构；pre是确定性治理前的可比较投影，不是角色修正后结果。
- No-Reviewer模型输出的`action_ready`是建议，不是审批决定。raw/pre HITL和完整门禁标记为N/A；
  可以比较其来源、证据、逐引用角色等分项，不能把N/A当作审批错误率或编排劣势。
- 每个请求都有独立追加式fsync账本；结构、引用、因果语言或数据库校验失败均不删除已有响应和usage。
  无usage请求作为未知费用，按预留额占用单次/方案/批次额度，实际费用需与Provider对账。
- 质量汇总每方案使用108个计划项为分母，工程失败和治理拒绝单列，未记录项显式报告。
  P50/P95包括已记录失败的耗时；尚未执行的计划项没有虚构延迟。
- 证据角色逐引用评分，同一ID的多个角色不静默覆盖；假设特定的语义相关性单独复核。
- 修复后的216次Mock另存`readiness-repaired/`；其Schema、文本与分数不是Sol质量结论。
- 未实施Case子集或恢复跳过；不执行“观察前12题后改配置再继续”的非冻结评估。
