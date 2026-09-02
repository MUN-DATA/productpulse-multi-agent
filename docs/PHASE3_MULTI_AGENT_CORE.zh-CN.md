# Phase 3：LangGraph Multi-Agent 核心图

## 1. 本阶段解决什么问题

Phase 2 的 Single Agent 需要自己决定查哪些来源，并在一个上下文中串行处理全部证据。Phase 3
把“任务路由”和“专业调查”分开：Coordinator 只读取异常任务并做确定性路由，Behavior、
Feedback、Change 三个 Agent 只接收本职责需要的字段，并行返回带来源 ID 的证据与专业发现。

本阶段终点是可恢复的多源证据包，不是最终根因结论。跨源证据审查、有限补查、实验规划、
Interrupt/HITL 和 Mock 写入仍属于 Phase 4。

## 2. 最小结构

```text
START
  -> Coordinator（任务字段 -> 按需来源）
       -> Behavior Analyst  --\
       -> Feedback Analyst  ----> Aggregate -> END
       -> Change Analyst    --/
```

- Coordinator 不读取 `evaluation`、Golden 真值或评分字段。
- 三个分支具有独立工具、来源类型、最小上下文、输出和失败边界。
- LangGraph 在同一 superstep 并行执行被选中的分支；`defer=True` 的 Aggregate 等待全部
  已路由分支结束。
- 单分支异常会被转换为结构化失败；其他成功证据保留，图状态为 `partial`，不会整图丢失。
- 图状态由专用 PostgreSQL Checkpointer 持久化，可通过 `thread_id` 读取最终快照。

## 3. 路由规则

当前路由是可测试的普通 Python 规则，不花模型费用：

- Behavior：所有已提供的指标异常任务都需要；
- Change：存在 `release_hint` 或任务明确提到版本、发布、配置、回滚等变更；
- Feedback：任务要求生成 Issue/实验草案，或明确提到反馈、评论、客服、工单等用户信号。

英文关键词使用词边界匹配，避免把 `conversion` 误判为包含 `version`。该规则只是 Phase 3
首版，可在正式评估后根据误路由数据调整；不得根据单个 Golden Case 真值硬编码。

## 4. 上下文与输出边界

- Behavior：时间窗、scope、`metric_key`、快照版本；不接收任务原文和 `requested_action`。
- Feedback：时间窗、scope、任务原文、快照版本；不接收 `metric_key`。
- Change：时间窗、scope、`release_hint`、快照版本；不接收 `requested_action`。
- Agent 只能接受自己来源且快照一致的 `EvidenceEnvelope`。
- 当前 `EvidencePreservingAnalysis` 是离线分析替身，只复述工具证据、反向信号和限制，不生成
  新事实，也不调用付费模型。Phase 4 接入 Reviewer 后再形成跨源假设和最终决策。

## 5. Checkpoint 安全边界

- 数据库：仅 `productpulse_dev`；
- Schema：`runtime_checkpoint`；
- 角色：`productpulse_checkpoint_writer`；
- 该角色可在 Checkpoint schema 建表和读写，但不能访问 `runtime` 或 `evaluation`；
- LangGraph 建立 `checkpoint_migrations`、`checkpoints`、`checkpoint_blobs`、
  `checkpoint_writes` 四张表；
- Golden 真值不会进入图状态或 Checkpoint。

## 6. 验证记录（2026-08-28）

```bash
.venv/bin/ruff check .
.venv/bin/pytest
```

结果：Ruff 通过；`68 passed`。覆盖：

- 简单任务、测量异常和证据不足任务的条件路由；
- 三个分支通过同步屏障证明在同一轮并行执行；
- 每个 Agent 的最小上下文字段；
- Feedback 超时后的 `partial` 状态与 Behavior/Change 证据保留；
- InMemorySaver 的状态快照；
- 相同 `thread_id` 重放时按来源替换旧分支结果，不重复累计证据；
- PP-G-001、PP-G-003、PP-G-005 使用真实 Repository/Tool 和 PostgreSQL Checkpoint 的端到端运行；
- 专用 Checkpoint 角色无法访问运行时业务表和 Golden schema。

三个代表 Case 的端到端结果分别返回 7、4、5 条证据，状态均为 `completed`，测试线程随后删除。
该结果只验证编排和数据边界，不代表 Multi-Agent 诊断质量已经优于 Single Agent。

## 7. 面试表达

“我没有把三个 Prompt 简单串起来，而是用 LangGraph 将确定性 Coordinator、三个最小上下文的
专业调查节点和延迟 fan-in 组合为状态图。分支在同一 superstep 并行运行；单源失败被隔离成
结构化 partial result。Checkpoint 使用独立 PostgreSQL schema 和无登录最小权限角色，Golden
真值与运行态完全隔离。Phase 3 只验证编排能力，是否优于 Single Agent 留到固定评估集验证。”
