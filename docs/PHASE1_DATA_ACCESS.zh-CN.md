# Phase 1 只读数据访问与确定性工具

## 1. 为什么需要这一层

Repository 把 SQL 和数据库权限封装在数据访问层；Tool 把来源记录转换成统一证据信封；FastAPI 只负责 HTTP 契约和错误映射。这样后续 Single Agent 与 Multi-Agent 可以复用完全相同的工具，而不直接拼 SQL 或接触 Golden 真值。

```text
HTTP / Future Agent
        ↓
Behavior / Feedback / Change Tool
        ↓
Read-only Repository
        ↓  SET TRANSACTION READ ONLY
productpulse_runtime_reader
        ↓
productpulse_dev.runtime
```

## 2. 输入和输出

三个工具当前都接收稳定的 `investigation_id`，根据调查的数据快照读取来源记录，并输出 `EvidenceEnvelope`：

- `evidence_id` 与原始记录 ID；
- `source_type` 和 `evidence_kind`；
- UTC 的业务时间与采集时间；
- 显式 scope；
- 克制性摘要；
- 工具、参数、快照和口径版本组成的 provenance；
- 数据限制。

### Behavior Tool

从分子和分母重新计算 observed、comparison、absolute delta 和 relative delta，并与存储聚合值核对。不一致时直接失败，不把错误指标传给未来 Agent。

### Feedback Tool

按稳定 `dedup_group` 聚合合成反馈，保留全部原始 `feedback_id`，同时保留自选择偏差等 limitations。当前是满足 PP-G-001 的最小可信分组，不是复杂 RAG。

### Change Tool

把 Flag、发布或配置记录转换为时间线证据，保留 exposure、模块、平台、版本、地区和“时间接近不代表因果”的限制。

## 3. 权限边界

- `productpulse_runtime_reader` 是 `NOLOGIN`、无超级权限的专用角色；
- Repository 连接后设置只读事务并 `SET LOCAL ROLE productpulse_runtime_reader`；
- 该角色只能 `USAGE runtime` 和 `SELECT runtime.*`；
- 它没有 `evaluation` Schema 权限；
- 应用配置会拒绝任何数据库名不是 `productpulse_dev` 的连接串；
- SQL 迁移、Seed 和验证另有 `current_database()` 守卫。

当前开发连接仍以本机 Owner 建立，再在事务内降权。生产式独立登录凭证和 Secret 管理仍为 `Planned`，不能把当前做法描述为生产级身份隔离。

## 4. API

当前只暴露按来源分开的只读接口，避免在 Phase 1 提前实现 Coordinator 或机械调用全部来源：

- `GET /health`
- `GET /v1/investigations/{investigation_id}/evidence/behavior`
- `GET /v1/investigations/{investigation_id}/evidence/feedback`
- `GET /v1/investigations/{investigation_id}/evidence/change`

未知 `investigation_id` 返回 404。API 时间统一返回 UTC。

本地启动：

```bash
export DATABASE_URL="postgresql://localhost:5432/productpulse_dev"
.venv/bin/uvicorn app.main:app --reload
```

## 5. 验证

2026-08-27 执行：

```bash
DATABASE_URL=postgresql://mun@127.0.0.1:5432/productpulse_dev \
  .venv/bin/python -m pytest
```

结果：`26 passed`。

覆盖：

- 错误数据库名拒绝；
- 确定性率值和 delta 计算；
- 非法分子/分母拒绝；
- 三类 PP-G-001 证据 ID；
- Feedback 原始 ID 可追踪；
- 只读事务拒绝写入；
- 运行时角色拒绝读取 Golden 真值；
- FastAPI 健康检查、成功响应和 404；
- API UTC 时间输出。
- PP-G-001 正常多源诊断、PP-G-003 新旧埋点别名、PP-G-005 同期变更与证据不足；
- 三个 Case 的快照隔离与一键重建。

另外实际启动 Uvicorn 并调用 Behavior 接口成功，返回 3 条结构化证据。

## 6. 当前限制

- Phase 1 验收时覆盖 PP-G-001/003/005 三个代表性数据快照；PP-G-002/004 已在 Phase 2 为五 Case Baseline 前置补齐，不改变 Phase 1 的历史验收口径。
- Phase 1 验收时 Behavior 从 161,830 条事件级合成数据计算率值；Phase 2 补齐 PP-G-002/004 后总量为 299,080，并加入 D1 retention Cohort 的最小确定性表达。
- Feedback 只有受控去重分组，没有向量检索、主题模型或 RAG。
- 没有超时、重试、连接池、Trace 和运行预算。
- 没有 Agent、LangGraph、Reviewer、Planner 或 HITL。
