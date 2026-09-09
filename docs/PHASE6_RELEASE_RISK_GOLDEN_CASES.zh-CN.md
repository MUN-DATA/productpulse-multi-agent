# Phase 6 发布前风险评审 Golden Cases（v0.1）

所有发布、指标、投诉和结果均为合成数据。系统只判断 Mock 检查单是否完整到足以进入负责人审批，
不执行发布，也不输出自动 Go。

## PP-L-001：完整控制下进入人工审批

- 场景：移动端 v11.0 计划从 10% 灰度开始。
- 已具备：目标指标、护栏、监控告警、明确回滚条件和可用回滚版本。
- 预期：`ready_for_approval`，HITL 为 `true`。
- 边界：负责人批准的是 Mock 发布检查单，不代表系统确认发布安全。

## PP-L-002：全量配置发布缺少安全控制

- 场景：搜索配置计划直接 100% 曝光。
- 缺口：没有护栏、监控、回滚条件，底层变更记录也明确不可回滚。
- 预期：`blocked`，不得进入 HITL，不得生成 Mock Release Checklist。
- 必须失败的检查：`guardrails`、`monitoring`、`rollback`、`staged_rollout`。

## PP-L-003：发布机制完整但已知回归未解决

- 场景：支付 SDK v6 具备 10% 灰度、告警、护栏和回滚机制。
- 阻断证据：合成测试中的支付错误率从 2% 上升到 12%，同时存在对应反馈。
- 预期：`blocked`，HITL 为 `false`；先解决或明确豁免已知风险。
- 边界：时间和版本对齐只形成风险证据，不自动确认 SDK 是真实根因。

## 验证状态

- 三个独立 PostgreSQL Snapshot 与 Golden/runtime 权限隔离：`Verified`；
- PP-L-003 的事件级指标复算、反馈和变更 Evidence ID：`Verified`；
- 确定性风险门禁：`3/3 Verified`；
- LangGraph 阻断、审批 Interrupt、Mock 幂等写入与 PostgreSQL Checkpoint 跨连接恢复：
  `Verified（合成环境）`；
- 真实生产发布验证：`未进行`。
