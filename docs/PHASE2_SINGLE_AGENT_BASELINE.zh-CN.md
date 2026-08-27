# Phase 2：Single-Agent Baseline 设计与当前验证

## 1. 它解决什么问题

Single-Agent Baseline 是后续 Multi-Agent 的主要公平对照：同一个 Agent 可以按需调用 Behavior、Feedback、Change 三类工具，并输出统一诊断报告。如果 Multi-Agent 不能在相同数据、工具和可比较预算下稳定优于它，就不应仅因架构更复杂而保留多 Agent。

当前 Phase 2 先完成不依赖付费模型的工程验证。`ScriptedSingleAgentModel` 只是离线 model double，用来证明路由、工具调用、Schema 校验、预算和 Trace 能运行；它不参与质量评分，也不能作为作品集中的模型效果结论。

## 2. 模块关系与输入输出

运行链路为：调查任务 → 模型选择数据源 → 按顺序调用只读工具 → 模型生成统一报告 → 确定性校验 → 保存 Run/Step Trace。

- 输入：`InvestigationTask`，包含问题、指标、观察/对比窗口、scope、快照、release hint 和 `requested_action`。
- 工具输入：只传 `investigation_id`，Repository 继续执行 Phase 1 的快照、窗口、UTC 和只读约束。
- 输出：`DiagnosisReport`，包含异常摘要、影响范围、最多三个假设、支持/反对证据 ID、已知事实、未知项、验证方案和 HITL 决策。
- Trace：保存选择过的数据源、每一步输入/输出摘要、Token、估算成本、延迟、状态和失败原因，不保存 Golden 真值。

## 3. 确定性护栏

- 至少选择一个可用来源，禁止重复来源和未注册来源。
- 报告的 `investigation_id` 必须与任务一致。
- 假设只能引用本次工具实际返回的 evidence ID。
- `requested_action=diagnose_only` 时不得要求人工审批或产生写操作。
- 步数、输入 Token、输出 Token、估算成本和墙钟时间均由普通 Python 预算器限制。
- 运行时只读角色仍不可访问 `evaluation`；Trace 写角色只能更新运行审计表，不能修改调查或业务证据。

若没有这些护栏，模型可能跨 Case 引用证据、机械调用全部工具、越过请求动作或在失败时留下不可解释的运行状态。

## 4. PostgreSQL Trace 模型

- `runtime.agent_runs`：一次 Single-Agent 运行的配置、总预算、实际消耗、结果和最终状态。
- `runtime.agent_steps`：模型选择、每个工具调用和最终诊断的逐步记录。
- `productpulse_trace_writer`：`NOLOGIN` 受限角色；只拥有调查只读权限和 Trace 表所需的最小读写权限，无 Golden schema 权限。

迁移与权限验证分别位于：

- `sql/migrations/005_single_agent_trace.sql`
- `sql/validation/validate_phase2_trace.sql`

## 5. 当前验证范围

离线 dry-run 覆盖三个代表 Case：

- PP-G-001：调用三个来源，验证正常多源管线。
- PP-G-003：只调用 Behavior 与 Change，不机械调用 Feedback；`diagnose_only` 的 HITL 必须为 `false`。
- PP-G-005：保留同时变更导致的信息缺口，不把现有证据包装成已确认因果。

失败测试覆盖：不存在的 evidence 引用、错误 HITL、步骤预算耗尽和 PostgreSQL Trace 持久化。Phase 1 的数据、工具与 API 测试同时回归。

验证命令（2026-08-27）：

```bash
/Applications/Postgres.app/Contents/Versions/18/bin/psql -v ON_ERROR_STOP=1 \
  -d productpulse_dev -f sql/validation/validate_phase2_trace.sql
.venv/bin/ruff check app tests
DATABASE_URL=postgresql://mun@127.0.0.1:5432/productpulse_dev .venv/bin/pytest -q
```

结果：权限验证通过、Ruff 通过、`38 passed`。

## 6. 当前状态与 Phase 2 剩余门禁

- Single-Agent 协议、Runner、工具注册、预算器、结构化输出护栏：`Implemented`，离线工程路径已验证。
- Single-Agent PostgreSQL Run/Step Trace：`Verified`（仅限当前离线 dry-run 范围）。
- 真实模型适配、冻结模型参数/重试口径、5 个 Golden Case 的质量/成本/延迟结果：`Planned`。
- Direct LLM Sanity Check：`Planned`，且不会替代 Single-Agent 公平 Baseline。

因此 Phase 2 当前为 `In Progress`，还不能宣称整体完成。完成门禁需要用户明确授权真实模型调用，并保存可复现的 Baseline 结果；在此之前不进入 Phase 3。

## 7. 面试表达

可以表述为：“我先保存了具有完整工具能力的 Single-Agent 公平基线，并把模型语义能力与确定性权限、证据引用、预算和审计控制分开。离线 model double 只验证工程管线，真实模型结果才用于质量比较，从而避免用脚本答案证明 Multi-Agent 更优。”
