# 独立留出集问题修复记录（Offline Verified）

## 目标与隔离原则

本轮修复 PP-ISSUE-024 的实验草案 HITL false negative，以及 PP-ISSUE-016 的证据角色误标。
PP-H-001—008、48 次模型输出和 v0.1 聚合成绩保持只读；测试使用新的通用开发输入，不读取 Golden
真值，也不把修复后结果回填到原留出报告。

## 修复一：确定性实验审批 v0.2

旧 No-Reviewer 路径把模型 `action_ready` 直接作为审批条件，导致完整 2×2 实验草案可能绕过 HITL。
新策略将三个概念分开：

1. `requested_action` 决定任务是否属于写操作；
2. Python 根据 target scope、主指标、护栏、风险、停止条件和回滚条件判断实验草案结构是否完整；
3. `blocking_evidence_gaps` 只表达进入审批前必须解决的明确阻断项。

对于 `draft_experiment`，结构完整且无阻断项时必须进入产品经理审批，No-Reviewer 的
`action_ready` 不能否决。若存在明确阻断项或结构不完整，则保持只读结果。Reviewer 分支已有一次
补查生命周期；补查耗尽后 Reviewer 仍声明未就绪时继续阻断，避免扩大原行为。

## 修复二：证据角色门禁

`counter_evidence` 表示反例、未复现范围或反向信号，不能作为某个异常假设的正向支持。新规则在三条
路径执行：

- 默认 No-Reviewer：从 `supporting_evidence_ids` 删除误标引用；同范围反向信号转入
  `contradicting_evidence_ids`，范围明确不相交的信号在 Graph State 记录为 `scope_gap`；
- Single Agent Baseline：发现同类输出立即失败，不让错误语义进入评估结果；
- Reviewer 实验分支：同样 fail closed。

修复没有把 scope gap 自动改成 contradiction，因为“Web 未下降”既不能证明移动端下降，也不能在
缺少移动数据时证明移动端没有下降。原 `DiagnosisReport` Schema 未修改，避免破坏冻结评估资产。

## 验收范围

新增开发回归覆盖：

- 完整实验草案即使模型 readiness=false 仍进入 Interrupt；
- 明确阻断缺口阻止实验审批；
- 不完整实验草案不进入审批；
- counter evidence 被移出正向支持并留下 scope-gap 审计；
- Single Agent 与 Reviewer 对相同角色违约 fail closed；
- Reviewer 补查耗尽且仍未就绪的历史边界不退化。

本轮只做确定性与本地 PostgreSQL 回归，不调用付费模型。只有建立新的留出 v0.2 后，才能声称修复
在未见案例上获得验证。

验证命令与结果：

```bash
DATABASE_URL=<project PostgreSQL 55432 URL> .venv/bin/pytest -q
# 220 passed

.venv/bin/ruff check app scripts tests
# All checks passed!
```
