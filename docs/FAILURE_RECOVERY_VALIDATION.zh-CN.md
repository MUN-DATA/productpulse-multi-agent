# ProductPulse 故障恢复与并发审批验证（Verified）

## 目标

本轮不增加 Agent，也不修改冻结的 Phase 5 正式评估结果。目标是在本地合成数据范围内验证：

1. 等待人工审批的 LangGraph 工作流在原进程退出后，能由新进程根据同一 `thread_id` 恢复；
2. Mock 写入已经提交、调用方没有收到响应时，重放不会生成重复产物；
3. 同一审批节点的相同或冲突请求并发到达时，数据库和审计保持一致；
4. 节点副作用已提交、节点完成状态尚未写入 Checkpoint 时，重放不会再次创建产物。

这组测试验证具体故障窗口，不把“使用了 Checkpoint”直接等同于“恢复可靠”。

## 事务与 Checkpoint 边界

```text
LangGraph Checkpoint                  PostgreSQL workflow transaction
--------------------                  -------------------------------
保存审批前状态                        获取 thread 级事务锁
        |                             查询已有审批
进程退出                              校验相同重放 / 冲突重放
        |                             原子写入 Mock artifact + decision
新进程按 thread_id 恢复               提交
        |                                      |
重放 approval 节点  <---- 响应丢失或进程退出 --+
        |
幂等读取已有决定并完成新 Checkpoint
```

`runtime.mock_artifacts` 与 `runtime.approval_decisions` 位于同一数据库事务，因此当前实现不存在“产物
已持久化、审批审计未持久化”的正常提交状态。更危险的窗口是事务已经提交，但应用进程在返回响应或
LangGraph 保存下一 Checkpoint 前退出；这时依赖稳定 `thread_id`、预览哈希和幂等键安全重放。

同一 `thread_id` 的决策使用 transaction-scoped advisory lock 串行化。锁只维持到事务结束，不需要
新增队列或常驻锁服务；不同工作流线程仍可并发处理。

## 已验证场景

- **等待审批后终止进程**：子进程将 PP-O-001 执行到 `approval_required`，关闭数据库连接后使用
  `os._exit(86)` 非正常退出；第二个全新 Python 进程重建 Graph 和 PostgresSaver，恢复相同线程并
  完成审批。
- **提交成功但响应丢失**：子进程完成审批事务后立即非正常退出，不输出结果；新进程以相同请求
  重放，返回 `created=false`，数据库中只有一条决定和一个 Mock 产物。
- **并发相同审批**：两个独立数据库事务同时提交相同决定；一个创建，另一个读取已提交结果，最终
  行数为一。
- **并发冲突审批**：同意和拒绝同时到达；先获得同一 thread 锁的决定成为审计事实，另一个得到
  明确冲突错误，产物状态与获胜决定一致。
- **提交后、Checkpoint 前退出**：工作流从 Interrupt 恢复并写入产物后，包装 Writer 立即终止
  进程，使节点结果无法写回 Checkpoint；第三个新进程重放同一 approval 节点，读取已有结果且不
  重复写入。

验证命令：

```bash
DATABASE_URL=<productpulse_dev URL> \
  .venv/bin/pytest tests/test_phase4_workflow_integration.py \
  tests/test_process_recovery_integration.py -q
# 10 passed

DATABASE_URL=<productpulse_dev URL> .venv/bin/pytest -q
# 195 passed
```

测试只连接数据库名固定为 `productpulse_dev` 的项目专属 PostgreSQL，不调用任何付费模型。

## 可以与不可以声称的结论

可以如实表述：

- 在本地 PostgreSQL 集成测试中验证了跨进程 Checkpoint 恢复；
- 对提交后响应丢失和提交后 Checkpoint 前退出采用幂等重放，未产生重复 Mock 写入；
- 同一工作流线程的并发相同审批收敛、冲突审批拒绝，并保留一致审计记录。

不能据此声称：

- 分布式 exactly-once；
- PostgreSQL 自身丢失或跨地域灾难恢复；
- 多实例高负载下的吞吐量、SLA 或生产可靠性；
- 对真实外部 Issue Tracker、实验平台等非事务性副作用已经验证。

## 简历候选表述（完成后证据）

- 基于 LangGraph PostgreSQL Checkpoint 实现跨进程 HITL 恢复，并通过进程终止故障注入验证审批等待
  状态可在新进程按 `thread_id` 继续执行。
- 以事务内幂等键、预览哈希和 thread 级 advisory lock 处理响应丢失及并发审批，在本地故障测试中
  保证每个审批线程至多生成一个 Mock 产物并保留一致审计。
- 覆盖“数据库提交成功但节点尚未 Checkpoint”的重放窗口，验证已完成副作用不会因 LangGraph
  节点重执行而重复落库，并明确不宣称分布式 exactly-once。
