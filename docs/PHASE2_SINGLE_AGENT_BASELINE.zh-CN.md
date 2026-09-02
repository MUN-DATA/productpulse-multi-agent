# Phase 2：Single-Agent Baseline 设计与当前验证

## 1. 它解决什么问题

Single-Agent Baseline 是后续 Multi-Agent 的主要公平对照：同一个 Agent 可以按需调用 Behavior、Feedback、Change 三类工具，并输出统一诊断报告。如果 Multi-Agent 不能在相同数据、工具和可比较预算下稳定优于它，就不应仅因架构更复杂而保留多 Agent。

当前 Phase 2 已完成不依赖付费模型的工程验证，并实现 OpenAI Responses API Provider Adapter。`ScriptedSingleAgentModel` 只是离线 model double，用来证明路由、工具调用、Schema 校验、预算和 Trace 能运行；它不参与质量评分，也不能作为作品集中的模型效果结论。真实 Provider 通过 `StructuredCompletionClient` 接入，不改变 Runner 或工具契约。

## 2. 模块关系与输入输出

运行链路为：调查任务 → 模型选择数据源 → 按顺序调用只读工具 → 模型生成统一报告 → 确定性校验 → 保存 Run/Step Trace。

- 输入：`InvestigationTask`，包含问题、指标、观察/对比窗口、scope、快照、release hint 和 `requested_action`。
- 工具输入：只传 `investigation_id`，Repository 继续执行 Phase 1 的快照、窗口、UTC 和只读约束。
- 输出：`DiagnosisReport`，包含异常摘要、结构化范围维度、最多三个假设、支持/反对证据 ID、已知事实、未知项、验证方案和 HITL 决策。范围统一表达为“维度名 + 值列表”，不允许任意 JSON 字典绕过严格 Schema。
- Trace：保存选择过的数据源、每一步输入/输出摘要、Token、估算成本、延迟、状态和失败原因，不保存 Golden 真值。

## 3. 确定性护栏

- 至少选择一个可用来源，禁止重复来源和未注册来源。
- 报告的 `investigation_id` 必须与任务一致。
- 假设只能引用本次工具实际返回的 evidence ID。
- `requested_action=diagnose_only` 时不得要求人工审批或产生写操作。
- 步数、输入 Token、输出 Token、估算成本和墙钟时间均由普通 Python 预算器限制。
- 付费批次另有共享 `SessionCostGuard`；每次发送前按输入保守估计和最大输出 Token 预留额度，超过批次上限时不发送请求。
- Prompt 固定为 `single-agent-v0.2`；结构化响应 Schema 由 Pydantic 模型提供。
- 只对明确的瞬时模型错误重试，默认最多两次；参数或 Schema 错误不得盲目重试，失败尝试的 Token 与成本必须累计。
- 运行时只读角色仍不可访问 `evaluation`；Trace 写角色只能更新运行审计表，不能修改调查或业务证据。

若没有这些护栏，模型可能跨 Case 引用证据、机械调用全部工具、越过请求动作或在失败时留下不可解释的运行状态。

## 4. PostgreSQL Trace 模型

- `runtime.agent_runs`：一次 Single-Agent 运行的配置、总预算、实际消耗、结果和最终状态。
- `runtime.agent_steps`：模型选择、每个工具调用和最终诊断的逐步记录。
- `productpulse_trace_writer`：`NOLOGIN` 受限角色；只拥有调查只读权限和 Trace 表所需的最小读写权限，无 Golden schema 权限。
- `productpulse_evaluator`：独立的 `NOLOGIN` 只读角色；能读取 Golden 表，但不能读取 `runtime`。Agent Runtime 与 Evaluator 不共享数据库角色。

迁移与权限验证分别位于：

- `sql/migrations/005_single_agent_trace.sql`
- `sql/validation/validate_phase2_trace.sql`
- `sql/migrations/006_evaluator_reader.sql`
- `sql/migrations/007_golden_source_contract.sql`
- `sql/validation/validate_phase2_evaluator.sql`

## 5. 当前验证范围

离线 dry-run 现已覆盖全部五个 Golden Case：

- PP-G-001：调用三个来源，验证正常多源管线。
- PP-G-002：定位 3DS 回跳节点和 Samsung 分群，同时保留支付授权稳定反证。
- PP-G-003：只调用 Behavior 与 Change，不机械调用 Feedback；`diagnose_only` 的 HITL 必须为 `false`。
- PP-G-004：区分高声量、低覆盖的真实崩溃与更能解释总体留存下降的 reminder 配置问题。
- PP-G-005：保留同时变更导致的信息缺口，不把现有证据包装成已确认因果。

PP-G-002/004 已补为事件级可重建 Seed；五 Case 当前共包含 299,080 条事件级合成数据。失败测试覆盖：不存在的 evidence 引用、错误 HITL、步骤预算耗尽、瞬时/非瞬时模型错误、Golden 权限隔离和 PostgreSQL Trace 持久化。Phase 1 的数据、工具与 API 测试同时回归。

确定性 Evaluator 当前自动计算 required source 覆盖、意外来源比例、必要证据覆盖、引用可用性、HITL 和验证约束完整度。根因 Top-1/Top-3、证据是否真正支持语义陈述、无依据结论和因果措辞仍明确标记为需要人工或独立 Judge 复核，不能用 ID 命中替代语义质量。

验证命令（2026-08-28）：

```bash
/Applications/Postgres.app/Contents/Versions/18/bin/psql -v ON_ERROR_STOP=1 \
  -d productpulse_dev -f sql/validation/validate_phase2_trace.sql
/Applications/Postgres.app/Contents/Versions/18/bin/psql -v ON_ERROR_STOP=1 \
  -d productpulse_dev -f sql/validation/validate_phase2_evaluator.sql
.venv/bin/ruff check app tests scripts
DATABASE_URL=postgresql://mun@127.0.0.1:5432/productpulse_dev .venv/bin/pytest -q
```

结果：五 Case Seed/权限验证通过、Ruff 通过、`59 passed`。

## 6. 当前状态与 Phase 2 剩余门禁

- Single-Agent 协议、Runner、工具注册、冻结 Prompt、严格结构化输出、OpenAI Responses API Adapter、有限重试、单次/批次预算和输出护栏：`Verified`（合成 Golden Case 与真实模型范围）。
- Single-Agent PostgreSQL Run/Step Trace：`Verified`，五个 Sol Case 均保存完整 Run/Step、Token、成本和延迟。
- 五 Case 确定性 Evaluator、结果导出和人工语义复核：`Verified`（首版合成数据基线范围）。
- Provider 计划已冻结：先用 `gpt-5.6-luna` 对 PP-G-003 冒烟，再用 `gpt-5.6-sol` 跑五 Case；`reasoning_effort=low`、每次最多 2200 输出 Token、批次成本上限 `$1.00`。模型价格快照和执行命令已实现并离线验证。
- 真实运行已完成：Luna PP-G-003 冒烟与 Sol 五 Case 共 12 次成功调用、无重试，合计 13,040 输入 Token、9,897 输出 Token，估算成本 `$0.2196056`。
- Sol 五 Case：1/5 通过全部确定性检查；人工 Top-1/正确克制口径为 5/5；平均 required source coverage 为 73.33%，平均 required evidence coverage 为 83%，HITL 正确 4/5，引用可用率 100%，P50 延迟 24,547 ms。
- 失败画像：PP-G-001/002/004/005 均漏选 Feedback；PP-G-005 还在证据不足时提前设计实验并触发 HITL。所有失败均保留，没有选择性删除或付费重跑。
- 固定结果位于 `artifacts/evaluation/baseline/phase2-single-agent-v0.1-20260828/`。
- Direct LLM Sanity Check：`Planned`，且不会替代 Single-Agent 公平 Baseline。

Phase 2 出口条件已满足：首版真实 Single-Agent 的质量、失败、成本、延迟和 Trace 已固定保存。基线不要求五 Case 全部通过；这些真实失败正是 Phase 3/4 必须在公平条件下尝试改善的目标。下一阶段可以进入 Phase 3，但不得改写或删除本基线。

## 7. 面试表达

可以表述为：“我先保存了具有完整工具能力的 Single-Agent 公平基线，并把模型语义能力与确定性权限、证据引用、预算和审计控制分开。离线 model double 只验证工程管线，真实模型结果才用于质量比较，从而避免用脚本答案证明 Multi-Agent 更优。”
