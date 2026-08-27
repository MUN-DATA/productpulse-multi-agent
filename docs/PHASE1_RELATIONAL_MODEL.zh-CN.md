# Phase 1 最小关系模型

## 1. 当前小步的范围

本设计把 Phase 0 已冻结的共享逻辑契约转换为 PostgreSQL 物理关系模型，覆盖：

- 用户或外部告警提供的调查任务；
- Behavior、Feedback、Change 三类只读来源记录；
- 跨来源统一证据信封；
- 信息缺口与针对性补查请求；
- 与运行时数据隔离的 Golden Case 真值和评分字段。

第一份实际 Seed 先实现 PP-G-001；关系模型通过复核后，又用相同结构实现 PP-G-003 和 PP-G-005。当前仍不创建 Agent、LangGraph、LLM、HITL 写入或完整 Trace 模型。

## 2. Schema 边界

ProductPulse 使用独立 PostgreSQL 数据库 `productpulse_dev`，不得将迁移或 Seed 应用到同一实例中的其他项目数据库。数据库内部再使用以下两层 Schema：

所有迁移、Seed 和校验 SQL 都包含 `current_database()` 守卫；连接目标不是 `productpulse_dev` 时，会在任何建表或数据删写前失败。

| Schema | 内容 | 预期访问者 |
|---|---|---|
| `runtime` | 调查任务、三类来源记录、统一证据、信息缺口和补查请求 | 后续只读工具与业务服务 |
| `evaluation` | Golden 根因、可接受答案、来源要求、预期 HITL、评分备注 | Seed 校验器和 Evaluator |

`evaluation` 与 `runtime` 物理分离，迁移会撤销 `PUBLIC` 对 `evaluation` 的权限。Phase 1 后续创建数据库角色时，只向 Agent Tool 使用的角色授予 `runtime` 中必要对象的只读权限。Schema 隔离本身不是最终安全证明；工具实现后仍必须加入自动化越权测试。

## 3. 最小关系

| 表 | 用途 | 关键约束 |
|---|---|---|
| `runtime.investigations` | 保存外部提供的异常任务 | 指标、观察/对照窗口、scope、`requested_action` 必填 |
| `runtime.behavior_observations` | 保存确定性行为聚合输入 | 分子分母非负、窗口有效、segment 为对象 |
| `runtime.feedback_items` | 保存可追踪反馈来源 | 原始 ID、事件/采集时间、主题和去重组 |
| `runtime.change_records` | 保存发布、Flag、配置与事故记录 | 模块、生效时间、exposure 和回滚能力 |
| `runtime.evidence` | 保存工具产生的统一证据信封 | 关联调查，来源、原始 ID、scope、provenance、limitations 必填 |
| `runtime.information_gaps` | 保存当前证据不能回答的问题 | 可标记是否阻塞请求的草案动作 |
| `runtime.follow_up_requests` | 保存针对缺口的补查请求 | 必须关联具体 gap，并保存受控参数和状态 |
| `runtime.product_events` | 保存事件级合成行为数据 | 稳定事件/用户/会话 ID、UTC 时间、版本与分群字段 |
| `runtime.behavior_analysis_specs` | 保存允许执行的预定义分析 | 明确分子/分母事件、观察/对照过滤和输出 scope |
| `evaluation.golden_cases` | 保存不可暴露给 Agent 的 Case 真值 | 根因、正确来源、预期 HITL 和评分备注 |
| `evaluation.golden_acceptable_hypotheses` | 保存允许匹配的根因表达 | 与 Golden Case 版本绑定 |
| `evaluation.golden_expected_evidence` | 保存 required/counter/distractor 证据要求 | 记录预期 evidence ID 和来源记录 ID |

本小步不提前持久化 Agent 假设、实验草案、审批、Run/Step/Attempt。它们分别在 Phase 2—4 根据最终输出和 Trace 契约加入，避免现在猜测未来工作流字段。

## 4. 三个 Case 的表达能力复核

### PP-G-001：正常多源诊断

| 需要表达的内容 | 关系模型落点 |
|---|---|
| Android v3.8 注册异常任务 | `runtime.investigations` |
| 漏斗、分群和 iOS 反例 | `runtime.behavior_observations` |
| invalid phone 反馈及 OTP 干扰反馈 | `runtime.feedback_items` |
| formatter Flag 与头像变更 | `runtime.change_records` |
| 工具输出的支持/反对/干扰证据 | `runtime.evidence` |
| Golden 根因、四项必要证据和预期 HITL | `evaluation.*` |

结论：可以表达完整三源诊断；该 Case 已有可重建事件级 Seed。

### PP-G-003：测量异常

| 需要表达的内容 | 关系模型落点 |
|---|---|
| `requested_action=diagnose_only` | `runtime.investigations.requested_action` |
| 新旧事件计数和下游行为稳定 | 多条 `behavior_observations`，使用 `event_count`/`downstream` 类型 |
| 埋点重命名 | `change_records.change_type='release'`、`module='analytics'` |
| 真实受影响群体为空 | `scope` 中相关维度可显式为 `null`，不伪造群体 |
| 预期 HITL 为 false | 仅存于 `evaluation.golden_cases.expected_hitl`，运行时由确定性规则计算 |

结论：模型没有假定“仪表盘下降必然是真实用户下降”，也没有把诊断请求强制绑定到 HITL；该 Case 已有使用新旧事件别名的可重建 Seed。

### PP-G-005：证据不足与补查

| 需要表达的内容 | 关系模型落点 |
|---|---|
| `requested_action=draft_experiment` | `runtime.investigations.requested_action` |
| 排序模型与库存过滤同时变更 | 两条独立 `change_records` |
| 首轮缺少 exposure/库存对账 | `evidence.limitations` 与 `information_gaps` |
| 请求针对性补查 | `follow_up_requests` 关联阻塞性 gap |
| 补查前不得进入 HITL | 由“开放且阻塞动作的 gap”确定性计算；Golden 期望留在 `evaluation` |
| 隐藏的真实根因 | 只进入 `evaluation.golden_cases.gold_root_cause` |

结论：模型允许“请求了实验草案，但证据尚不允许生成草案”，也没有强制单一根因；该 Case 已有同时包含两个变更和缺口限制的可重建 Seed。

## 5. 时间和可见性语义

- 所有时间使用 `timestamptz`，Seed 以 UTC 明确写入。
- `observed_*` 表示业务事件/聚合窗口；`collected_at` 表示 ProductPulse 获得记录的时间；两者不可互换。
- 对照窗口由调查任务明确提供，后续 LLM 不得猜测。
- JSONB scope 的未知维度应保存为 `null` 或空数组，不能省略后被误认为“不受限制”。
- Golden 表不得被运行时工具查询；`gold_root_cause`、`expected_hitl` 等字段不会出现在 `runtime` Schema。

## 6. 可重建 Seed 规则

`sql/seeds/pp_g_001.sql` 只删除 PP-G-001 的显式稳定 ID，再重新插入同一数据。它不会清空整个数据库，因此可以安全重复运行，并避免误删未来 Case。

建议执行顺序：

```bash
psql -d postgres -v ON_ERROR_STOP=1 -f sql/bootstrap/create_productpulse_dev.sql
export DATABASE_URL="postgresql://localhost:5432/productpulse_dev"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/migrations/001_initial.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/migrations/002_runtime_reader.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/migrations/003_event_level_behavior.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/migrations/004_comparison_event_alias.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/seeds/pp_g_001.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/validation/validate_pp_g_001.sql
```

三个代表性 Case 可使用以下入口重复构建和校验：

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/seeds/all_representative.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/validation/validate_all_representative.sql
```

## 7. 本轮验证记录

2026-08-27 使用不映射主机端口、不复用既有数据卷的临时 PostgreSQL 16 容器完成：

1. `001_initial.sql` 执行成功；
2. `pp_g_001.sql` 连续执行两次成功，验证 Case 级可重建性；
3. `validate_pp_g_001.sql` 通过，输出 3 条行为记录、5 条反馈记录、2 条变更记录和 7 条预期证据；
4. 校验确认 `behavior:segment:001` 相对变化为 `-0.12`；
5. 校验确认 `runtime` 不含 Golden 真值字段，`PUBLIC` 无 `evaluation` Schema 的 `USAGE` 权限。

临时容器随后自动删除；没有连接或修改其他项目的 PostgreSQL、容器或数据卷。

用户确认使用本机 PostgreSQL 后，又在 PostgreSQL 18 实例中创建了独立数据库 `productpulse_dev`，并只在该库中重新执行迁移、Seed 和验证。当前模型为 `runtime:9`、`evaluation:3`；既有 `agent_bi`、`mun` 数据库没有执行 ProductPulse SQL。

当前最小 PostgreSQL 模块为 `Verified`：迁移、三个代表性 Seed、仓储读取、只读事务和 Tool 越权测试均已通过。验证范围仍仅限合成数据，不代表生产验证。
