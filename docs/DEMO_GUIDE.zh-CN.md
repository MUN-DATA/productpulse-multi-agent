# ProductPulse 面试 Demo 指南

## 目标

控制在 8–10 分钟，证明系统可重建、可解释、会阻断错误动作，并诚实展示评估失败。不要现场运行付费
模型；正式结果已经冻结在仓库中。

## 演示顺序

1. 运行 `make demo`，展示 PostgreSQL 健康、迁移/Seed 完成和 FastAPI 健康状态。
2. 打开 `/docs`，展示行为、反馈、变更证据接口以及两个 Phase 6 接口。
3. 运行 `make demo-smoke`，展示 PP-O-001 的两个机会候选和 PP-L-003 的阻断风险。
4. 讲 PP-G-001：Coordinator 为什么需要 Behavior、Feedback、Change 三条并行证据。
5. 讲 HITL：系统在写 Mock Artifact 前 Interrupt，批准后从 Checkpoint 恢复并幂等写入。
6. 打开 Phase 5 正式报告，说明 Multi-Agent 19/20，反而低于 Single/No-Reviewer 的 20/20。
7. 结束时明确：全部是合成数据，系统生成待验证假设，不自动确认因果或执行真实发布。

## 推荐讲法

“我没有把 Agent 数量当成结果。这个项目先冻结 Golden Case 和公平 Baseline，再实现多源证据、
状态图和审批。正式评估发现 Reviewer 在一个 Case 上降低了排序质量，所以我保留失败结果，并把
No-Reviewer 设为默认路径。真正稳定的边界——SQL 计算、权限、预算、审批、幂等——全部由确定性
代码控制。”

## Demo 故障预案

- 8000 端口占用：先停止占用进程，或临时修改 Compose 的宿主端口。
- 55432 端口占用：只修改 Compose 宿主端口，容器内部仍使用 5432。
- 初始化异常：运行 `docker compose logs db` 检查具体迁移，不要删除其他项目的数据卷。
- 确认要重建本项目时才运行 `make reset`；它会删除名为
  `productpulse_multi_agent_postgres` 的 ProductPulse Docker volume。
