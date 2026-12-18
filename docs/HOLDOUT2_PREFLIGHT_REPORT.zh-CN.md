# PP-H2 第一阶段预检报告

## 结论

2026-09-18追加：后续可信度审查曾阻断正式运行，已修复五项评测基础设施缺陷。
最新结论见[可信度检查及修复报告](HOLDOUT2_READINESS_AUDIT.zh-CN.md)。以下记录保留为第一阶段历史，
不能把原230项回归当作修复前Runner完全可信的证明。当前冻结106项资产，修复后全量251项通过，
新的216次零费用Mock保存在`readiness-repaired/`；仍未授权或运行付费评估。

PP-H2 第一阶段已经建立完整资产，当前状态为：`Frozen / Mock Verified / Paid Not Authorized`。
36 个独立 Case 与 216 次重复工作流不是同一个数字：36 是问题集合大小，216 是两个方案各重复三次
后的计划执行次数。当前只运行了 216 次零费用结构性 Mock，没有调用真实模型，不能报告为质量成绩。

## 数据与防泄漏

- 类别分布：`6 + 6 + 5 + 5 + 4 + 4 + 3 + 3 = 36`；
- 新增运行时记录：72 个行为规格、65,904 条事件、72 条反馈、72 条变更；
- 新增评估真值：36 个基础 Golden、108 个可接受假设、216 个 Evidence 角色记录；
- 与 PP-G、PP-H、PP-O、PP-L、PP-R 和测试 ID 无重叠；
- 标题与问题规范化后无精确重复；
- 标题近似比较与推理签名 Jaccard 检查无超阈值近似同构；
- Runtime Investigation、Golden、Manifest、Snapshot 和 Evidence 集合已逐 Case 对齐；
- Runtime Reader 无 Golden 权限，Evaluator 无 Runtime 权限。

冻结哈希清单位于 `evaluation/suites/holdout-v0.2.lock.json`，覆盖数据集、Seed、Migration、Schema、
Prompt、模型适配、预算/重试、Coordinator、Repository、Tool、治理规则、Runner 和 Evaluator。

## Mock 审计

`artifacts/evaluation/holdout-v0.2/mock-preflight.jsonl` 保留全部 216 条结构运行记录：

- 实际付费模型调用：0；
- 专业 Agent 调用：324；
- 工具调用：648；
- No-Reviewer：108 条完成；
- Single Agent：54 条完成、54 条按设计触发 evidence-role fail closed；
- 费用：`$0`。

Mock Model Double 故意在偶数 Case 注入 counter-as-support 违约，以同时覆盖正常和治理异常路径；
它不读取 Golden，也不模拟 Sol 语义质量。因此 Mock 的 Top-1、确定性分数或方案差值一律不能写进
简历和正式结论。

## 调用与费用估算

- 216 次 workflow case-run；
- 324 次无重试基础模型调用；
- 最多 648 次实际 Provider attempt；
- 预计输入/输出 Token：376,766 / 309,123；
- 经验估算：`$7.689524`；
- 建议方案上限：Single `$5.10`，No-Reviewer `$4.60`；
- 建议批次总上限：`$9.70`。

正式结果必须用实际 attempt、Token、成本和延迟替换估算值。

## 已发现并修复的问题

首次事件重建暴露出 SQL 与 Python 小数舍入顺序不同：SQL 从未舍入分数直接计算 delta，而 Python
先把两个 rate 各自量化到 8 位，再计算 delta。部分规格因此出现 `1e-8` 偏差并被工具拒绝。Seed
已改为相同的两阶段舍入口径，72 个规格全部通过复算。

此外，旧 H1 `planned_model_calls=48` 实际表示 48 个工作流 Case-run，没有反映 Single Agent 每次
包含两次模型调用。PP-H2 已把 workflow、Provider attempt 和专业 Agent 调用拆开计数，旧报告保持
只读，不回写历史数字。

## 未完成边界

- 未执行任何 Sol 付费调用；
- 没有新的 Top-1、Top-3、语义质量、成本或延迟对照结论；
- 没有未参与开发的真实独立复核者；
- 匿名 Packet 生成器和 Ledger 模板已就绪，但只有正式输出产生后才能生成 216 项复核包；
- 不得把合成数据结果外推为生产准确率、SLA、真实因果发现或商业收益。

## 验证记录

- `.venv/bin/pytest -q`：230 项通过；仅有现有 Starlette/httpx 弃用提示；
- 其中包含 PostgreSQL 三方一致性、双向角色隔离、跨进程恢复、响应丢失重放、Checkpoint 前退出、
  并发相同/冲突审批、advisory lock、原子 Mock 写入、预算/重试/超时与最大步骤回归；
- `sql/validation/validate_holdout2.sql`：通过，确认 36/72/65,904/72/72/108/216 行数契约；
- `.venv/bin/ruff check .`：通过；
- `git diff --check`：通过；
- `scripts/run_holdout2_batch.py` 无 `--execute`：在 Client 创建前拒绝，并输出完整预检；
- 未执行 `git add`、`git commit`、`git push`、PR 或部署。
