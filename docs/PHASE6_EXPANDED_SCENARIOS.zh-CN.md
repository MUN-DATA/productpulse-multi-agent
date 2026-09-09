# Phase 6：扩展业务场景（Verified）

## 1. 本阶段目标

Phase 6 不重新搭一套 Agent。它复用 Phase 1—5 已验证的 PostgreSQL、行为/反馈/变更证据、
Coordinator、专业调查 Agent、Checkpoint、Trace、审批和 Mock 幂等写入，把核心诊断能力扩展到：

1. 用户反馈与需求机会发现；
2. 发布前风险评审。

所有数据继续为明确标注的合成数据；系统只输出待验证机会和风险检查单，不宣称真实商业收益，
也不执行真实产品、实验或发布操作。

## 2. Phase 6 入口门禁

Phase 5 的 Go/No-Go 已落实为代码：

- `no_reviewer` 是默认核心路径；
- Reviewer v0.3 只有显式实验开关才能选择；
- `deterministic-approval-v0.1` 从 `requested_action`、阻断性缺口和确定性草案状态计算 HITL；
- Mock Issue 即使保留调查缺口也必须由产品负责人审批；
- Mock Experiment 在阻断性证据缺口未解决时不得进入审批；
- 新增 `opportunity_discovery`、`pre_release_risk_review` 任务类型，以及
  `mock_opportunity`、`mock_release_checklist` 审批写入类型。

迁移为 `sql/migrations/013_phase6_task_and_artifact_types.sql`，数据库契约验证为
`sql/validation/validate_phase6_entry.sql`。

## 3. 扩展场景一：需求机会发现

### 解决的问题

高声量反馈不一定代表高价值机会：重复工单、少量高活跃用户或导入噪声可能制造虚假热度；反之，
中等声量但能与行为摩擦和受影响范围对齐的主题，更值得进入验证。

### 最小输入与输出

输入候选包含：反馈总量、去重请求者、受影响/可用会话、行为相对变化、三类 Evidence ID 和证据
缺口。`opportunity-scoring-v0.1` 用确定性权重计算：

- 去重需求信号 30%；
- 行为摩擦 35%；
- 受影响范围 20%；
- 多源证据覆盖 15%。

只有达到 `0.65` 且具有行为证据的候选才进入 `validate` 并生成待审批 Mock Opportunity；只有反馈
声量的候选最多进入监控，不得直接宣称需求价值。分数是排序启发式，不是收益预测。

### 当前状态

- 任务、候选、分数组件、排序和输出契约：`Implemented`；
- 声量与行为冲突、重复反馈去重、错误 Evidence ID 和审批边界：`Verified（离线）`；
- FastAPI 确定性评分接口与 PostgreSQL `mock_opportunity` 审批写入：`Verified（合成集成）`；
- PP-O-001—003 的业务真值、差异轴和准入门禁：`Verified（合成数据）`；
- 3 个独立 Snapshot、13,910 条事件、1,575 条反馈、4 项行为规格、2 条变更和 4 个候选：
  `Verified（PostgreSQL 可重建）`；
- Opportunity Repository 与 Signal Builder 从原始反馈、行为计算和 Change Evidence ID 重建评分输入：
  `Verified（不读取 Golden 真值）`；
- LangGraph 评分、确定性 HITL、审批/拒绝、Mock 幂等写入及 PostgreSQL Checkpoint 跨连接恢复：
  `Verified（合成集成）`；
- 数据驱动 FastAPI Signal 接口：`Verified（合成集成）`；
- PP-O-001—003 独立 Evaluator 门禁：`3/3 Verified（确定性离线）`；
- 仓库全量回归：`181 passed`，Ruff 通过；
- 真实模型语义评估：`Deferred`，当前排序无需 LLM，且本轮没有付费授权。

### 数据流与隔离

`runtime.feedback_items / product_events / change_records` → 来源 Repository → 确定性 Signal Builder
→ `opportunity-scoring-v0.1` → LangGraph 审批断点 → 经产品负责人批准后写入 `mock_opportunity`。

运行角色只能读取 `runtime.opportunity_candidates`，不能读取
`evaluation.golden_opportunity_cases`；Evaluator 角色的权限方向相反。PP-O-002 同时保留反馈的
`observed_at` 和延后的 `collected_at`，避免把历史导入时间误当成真实需求发生时间。

## 4. 扩展场景二：发布前风险评审

该场景复用 Change、Behavior 和 Feedback 证据，检查目标指标、护栏、灰度、监控、已知风险和
回滚条件。`release-risk-policy-v0.1` 只输出两种状态：

- `ready_for_approval`：检查单完整，可以由产品/版本负责人审批，但不代表自动 Go；
- `blocked`：缺少任一关键控制或仍有未解决风险，不进入 HITL，也不写 Mock Artifact。

PP-L-001—003 覆盖完整灰度计划、缺少多项控制、机制完整但已有明确回归三类非同义 Case。
PostgreSQL Seed、三类来源 Evidence ID 校验、独立 Evaluator、FastAPI、LangGraph、HITL、Mock
幂等写入和跨连接 Checkpoint 恢复均已 `Verified（确定性合成环境）`。详见
`docs/PHASE6_RELEASE_RISK_GOLDEN_CASES.zh-CN.md`。

## 5. Phase 6 出口条件

- 两个扩展场景各有独立输出 Schema 和至少三个非同义 Golden Case；
- 需求机会排序能拒绝高声量无行为支持和重复导入噪声；
- 发布风险检查能阻止缺少护栏、监控或回滚条件的 Go 建议；
- 两个场景均通过 PostgreSQL Seed、工具、图、Checkpoint、审批、幂等写入和 API 集成测试；
- 使用离线 Model Double 完成主要门禁；任何真实模型评估仍需用户重新明确授权；
- README 只能陈述合成环境中已经验证的能力。

以上出口条件均已满足；加入 Phase 7 readiness 门禁后当前全量回归为 `190 passed`。两个扩展场景的决策核心是确定性规则，因此不需要用 LLM Model Double
伪装一个没有必要的模型步骤；本阶段没有真实模型调用。Phase 6 状态为 `Verified`。
