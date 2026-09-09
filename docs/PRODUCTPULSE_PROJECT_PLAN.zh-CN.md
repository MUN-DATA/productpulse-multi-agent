# ProductPulse 项目计划

## 1. 文档信息

- 项目：ProductPulse: Multi-Source Product Anomaly Diagnosis and Experiment Planning Multi-Agent Platform
- 当前阶段：Phase 7——交付（Verified，本地合成环境）
- 基线日期：2026-08-27
- 数据性质：仅使用明确标注的合成数据
- 当前事实：Phase 0—5 已通过；项目已连接 Private GitHub；四方案二十 Case 正式结果已固定；
  Phase 5 结论为 No-Reviewer 作为默认核心候选，Reviewer v0.3 仅保留为实验分支

## 2. 一句话定位

ProductPulse 位于 BI、埋点、客服、发布和实验系统之上，按需协调专业 Agent，从行为、反馈和变更等来源收集可追踪证据，生成和审查产品异常的根因假设，并在人工审批前形成验证或实验草案。

它不替代源系统，不自动确认因果关系，不直接执行线上实验、发布或原始数据修改。

## 3. 场景优先级

1. 核心场景（约 70%）：版本发布或配置调整后的产品指标异常诊断。
2. 扩展场景一（约 20%）：把用户反馈与真实行为关联，识别有证据支持的需求机会。
3. 扩展场景二（约 10%）：发布前风险评审、监控、灰度和回滚检查单。

两个扩展场景必须复用核心 Agent、工具和数据底座，且在核心场景完成并验证前保持 `Planned`。

## 4. 技术职责图

| 层 | 计划职责 | 不承担的职责 |
|---|---|---|
| FastAPI | API 契约、参数校验、运行/审批入口、状态查询 | Agent 推理与统计计算 |
| LangGraph | 有状态编排、条件路由、并行、Checkpoint、Interrupt、恢复 | 包装每个普通函数 |
| LangChain | Provider、消息模板、结构化输出、必要的 Tool/Retriever 适配 | 绑定全部业务代码 |
| PostgreSQL | 合成业务数据、结构化证据、运行状态和审计持久化 | 让 LLM 任意写入 |
| 普通 Python | 指标、窗口、统计、规则、预算、幂等和业务校验 | 自然语言语义判断 |
| LLM | 任务理解、文本归纳、候选假设、冲突解释、草案表述 | SQL/指标/显著性/权限/审批决策 |

## 5. 模块初始状态

初始化规则：除文档外，所有功能均未实现。

| 模块 | 初始状态 | 进入 Implemented 的最低证据 | 进入 Verified 的最低证据 |
|---|---|---|---|
| FastAPI 基础服务 | Verified | 服务可启动、契约可调用 | API 自动化测试通过 |
| PostgreSQL 最小模型 | Verified | 迁移和 seed 可运行 | 数据约束与仓储测试通过 |
| 合成异常数据 | Verified | 可重建最小数据集 | 与 Golden Case 真值自动核对 |
| Behavior Tool | Verified | 返回结构化指标证据 | 固定输入的数值测试通过 |
| Feedback Search Tool | Verified | 返回带原始 ID 的证据 | 检索/分类回归测试通过 |
| Change Tool | Verified | 返回变更与事件时间线 | 时间和关联规则测试通过 |
| 单 Agent Baseline | Verified | 固定集可端到端运行 | 首版五 Case 指标、成本、延迟和失败已保存 |
| Coordinator | Verified | 可按需路由 | 代表任务与误匹配回归测试通过 |
| 三个调查 Agent | Verified（离线编排范围） | 独立契约/权限/上下文可运行 | 来源/快照/最小上下文和失败测试通过 |
| 并行调查与部分失败 | Verified | 可聚合成功/失败分支 | 并行屏障与注入失败恢复测试通过 |
| Evidence Reviewer | Verified（实现）/ Deferred（默认启用） | 可输出支持/反对/缺口/排序 | 正式评估未证明独立增益，PP-G-007 出现排序退化 |
| Experiment Planner | Verified（首版五 Case 范围） | 可输出受约束验证草案 | 五 Case 约束/HITL 通过 |
| PostgreSQL Checkpoint | Verified | 状态按 thread 保存 | 三个代表 Case 写入、读取、清理及权限测试通过 |
| HITL/审批恢复 | Verified（合成工程范围） | 能暂停、保存、审批后恢复 | PostgreSQL 跨连接批准/拒绝与重放测试通过 |
| Mock 写入与审计 | Verified（合成工程范围） | 业务层幂等写入 | 批准/拒绝/相同重放/冲突重放测试通过 |
| Tracing/成本/延迟 | Verified（四方案范围） | Run/Step/Attempt 可记录 | 80 次正式调用、四种独立身份与成本汇总已核对 |
| 正式 Evaluation | Verified | 四种方案跑固定集 | 80 次正式运行、盲审、失败分析与 Go/No-Go 报告已保存 |
| Docker Compose | Verified | 本地容器可启动 | PostgreSQL 18 空卷、API、Smoke 与容器内 190 测试通过 |
| 扩展场景一 | Verified | 机会任务、确定性评分、API 与 Mock Opportunity 写入已运行 | PP-O-001—003 通过 |
| 扩展场景二 | Verified | 核心组件复用运行 | PP-L-001—003 通过 |
| MCP 加分项 | Planned | 1—2 个 Mock 系统接入 | 集成与失败测试通过 |

## 6. 分阶段路线与出口条件

### Phase 0：业务与评估先行

交付业务边界、人工流程、共享逻辑数据契约、字段可见性、时间语义、输出契约、5 个 Golden Cases、四个评估方案、指标、Multi-Agent 成功标准及停止/降级条件。不实现数据库物理模型或 Agent 代码。

### Phase 1：数据与确定性分析

将 Phase 0 的共享逻辑契约落为核心场景需要的 PostgreSQL 最小物理表、约束、迁移和合成数据，实现 FastAPI 基础、三个只读工具与确定性指标函数，并用单元测试锁定真值。

Phase 1 出口条件：

- [x] 使用独立 `productpulse_dev`，所有 SQL 有目标数据库守卫。
- [x] `runtime` 与 `evaluation` 物理隔离，运行时角色不能读取 Golden 真值。
- [x] PP-G-001/003/005 可独立且一键重建，覆盖正常回归、测量异常和证据不足。
- [x] Behavior 从事件级数据确定性计算并核对指标。
- [x] Feedback 保留原始反馈 ID，Change 保留时间、scope 和限制。
- [x] 三个来源工具具有独立 Repository、结构化输出和只读 API。
- [x] 数据库名、超时、只读权限、UTC、快照隔离和 API 行为有自动化测试。
- [x] 测试、静态检查、依赖检查通过，且没有真实模型依赖。

### Phase 2：单 Agent Baseline

一个 Agent 访问与 Multi-Agent 相同的工具并遵循相同最终输出 Schema，固定保存质量、成本、延迟和 Trace。后续方案必须使用同一数据快照、工具契约、模型配置，以及可比较的预算、超时和重试口径进行公平比较。Direct LLM 仅作为无工具、无内部数据的 Sanity Check，不作为证明 Multi-Agent 增益的主要对照。

### Phase 3：LangGraph Multi-Agent 核心图

实现 Coordinator、三个调查 Agent、最小上下文、条件路由、并行、部分失败、Checkpoint 和核心场景端到端运行。

Phase 3 出口条件：

- [x] Coordinator 只依据运行时任务做确定性按需路由，不读取 Golden 真值。
- [x] Behavior/Feedback/Change Agent 具有独立工具、最小上下文、输出验证和失败边界。
- [x] 已路由分支在同一 LangGraph superstep 并行执行，并在延迟节点汇合。
- [x] 单分支失败返回 `partial`，成功分支证据不丢失。
- [x] PostgreSQL Checkpoint 使用独立 schema/角色，无法访问 runtime/evaluation。
- [x] PP-G-001/003/005 使用真实 Repository/Tool/Checkpoint 端到端通过。
- [x] 全量 Ruff 与 68 项测试通过；本阶段没有付费模型调用。

### Phase 4：Reviewer 与 HITL

加入可验证审查规则、有限补查、Planner、Interrupt、审批恢复、Mock 幂等写入和审计。

完成记录：Reviewer 护栏、一次补查与二次审查、Planner、PostgreSQL Interrupt 恢复、Mock
幂等写入/审计、真实 Structured Reviewer 和节点 Trace 均已验证。Sol 五 Case 为 5/5 确定性
通过、人工 Top-1 4/5、Top-3 5/5，总成本 `$0.371184`；PP-G-004 排序退化被保留。

### Phase 5：正式评估

扩充到 30—50 个固定 Case，对比直接 LLM、单 Agent、完整 Multi-Agent、无 Reviewer 消融；完整报告成功、失败、成本和延迟。

本阶段已完成并标记为 `Verified`。20 个诊断质量 Case、10 个工程可靠性 Case、四方案正式
Runner、独立 Trace、80 次 Sol 正式运行、盲审、成本/延迟对比和 Go/No-Go 报告均已保存，详见
`docs/PHASE5_FORMAL_EVALUATION.zh-CN.md` 与
`docs/PHASE5_FORMAL_EVALUATION_REPORT.zh-CN.md`。

2026-09-03 Reviewer v0.2 Candidate 真实批次成本 `$0.277676`：PP-G-004 Top-1 排序目标修复，
但 PP-G-002 结构化语义校验失败、PP-G-005 必要证据覆盖仅 0.8，全五 Case 确定性为 3/5，
因此 Candidate 门禁失败并保留原始结果。Phase 5 继续保持 `In Progress`。
Reviewer v0.3 随后加入通用证据义务和失败响应可观测性，并完成离线验证与付费复验。

Reviewer v0.3 随后完成真实五 Case Candidate：确定性、人工 Top-1/正确克制和 HITL 均为 5/5，
成本 `$0.489188`，P50 延迟 54,253 ms。PP-G-004 保留一处证据角色误标，且五 Case 均在无新增
证据情况下执行第二轮 Reviewer。v0.3 作为带已知限制的候选冻结，Phase 5 仍为 `In Progress`。

现已实现并验证 `follow-up-routing-v0.1`：只有真正新增证据才进行第二轮 Reviewer；零新增/重复
证据按阻塞性直接结束或进入审批。另已建立 30 Case 机器可读目录和双层准入校验，其中 20 个为
诊断质量、10 个为工程可靠性。PP-G-001—020 共 20 个质量 Case 与 PP-R-001—010 共 10 个
工程 Case 均已验证；工程 Case 绑定测试证据且不进入诊断质量分母。正式二十 Case 三方案离线
预检已验证公平字段和数据库快照一致；四方案正式批次总成本 `$3.054724`，低于 `$4.00`
授权上限。盲审 Top-1 为 Direct `11/20`、Single `20/20`、Multi `19/20`、No-Reviewer
`20/20`；确定性门槛分别为 `0/20`、`6/20`、`14/20`、`19/20`。Reviewer 未证明独立增益，
因此 No-Reviewer 被选为下一阶段默认核心候选，Reviewer 降为实验分支。Phase 5 已完成。

### Phase 6：扩展场景

先需求机会发现，再发布前风险评审；仅复用和扩展已有能力。

当前已完成 Phase 6 入口门禁：`deterministic-approval-v0.1` 修复正式评估暴露的 Issue 草案
HITL false negative；No-Reviewer 成为代码中的默认核心路径，Reviewer 需显式实验开关。数据库
已加入三类任务和四类 Mock artifact 约束。

需求机会发现第一条无付费模型纵切面已经完成：确定性机会评分会综合去重需求信号、行为摩擦、
影响范围和多源覆盖；仅有高声量反馈不能直接形成机会草案。PP-O-001—003 已有独立 PostgreSQL
Snapshot、事件/反馈/变更 Seed、Repository、Signal Builder、FastAPI、LangGraph、HITL、Mock
幂等写入和跨连接 Checkpoint 恢复。Evaluator 在与运行时隔离的 Golden 真值上 `3/3` 通过。
需求机会场景状态为 `Verified（确定性合成环境）`，详见
`docs/PHASE6_EXPANDED_SCENARIOS.zh-CN.md`。

发布前风险评审也已完成 PP-L-001—003：完整检查单只进入负责人审批，不自动 Go；缺少护栏、
监控、回滚或分阶段发布会阻断；已有未解决回归即使发布机制完整也会阻断。该场景已通过独立
PostgreSQL Seed、三类 Evidence ID、FastAPI、LangGraph、HITL、Mock 幂等写入、Checkpoint
跨连接恢复和隔离 Evaluator 验证。Phase 6 两条扩展场景均已 `Verified（合成环境）`。

### Phase 7：交付

已完成 Docker Compose、README、架构/数据流图、Demo、API 示例、评估报告、失败分析、技术取舍、
面试材料和中英文简历描述。PostgreSQL 18 空卷启动、全部迁移/Seed、API readiness、Demo Smoke 和
容器内 `190 passed` 已验证。云部署与真实企业数据接入不属于当前已验证范围。

## 7. Phase 0 验收标准

以下项目全部满足后，Phase 0 才可结束：

- [x] 核心用户、触发条件、当前人工流程和痛点有清晰描述。
- [x] 核心与扩展场景的优先级、输入、输出和非目标明确。
- [x] 行为、反馈、变更三类数据源的共享逻辑字段、证据 ID、可见性和时间语义已定义。
- [x] 五个 Golden Cases 均包含真值、可接受假设、正确数据源、必要/干扰证据、影响群体、验证动作、HITL 和补查/拒答条件。
- [x] Direct LLM Sanity Check、单 Agent、完整 Multi-Agent、无 Reviewer 消融的比较协议已定义，且单 Agent 被明确为主要公平 Baseline。
- [x] 指标有明确计算口径，且不预设 Multi-Agent 胜出。
- [x] Multi-Agent 成功标准、停止/降级条件和前三项风险已有记录。
- [x] 所有非文档功能状态均为 `Planned`，没有实现或验证的暗示。
- [x] 用户审阅并确认 Phase 0 文档后，才进入 Phase 1。

Phase 0 已于 2026-08-27 经用户明确确认通过。Phase 1 出口条件随后全部满足，并按用户继续推进阶段的指令进入 Phase 2。

## 8. Multi-Agent 成功与降级条件

完整 Multi-Agent 的价值应体现在复杂、多源、冲突型 Case，而不是 Agent 数量。正式阈值将在首批实测后冻结；Phase 0 先定义判断原则：

- 在相同评估集和可比预算下，必要证据覆盖、无依据结论率或冲突识别至少有一项稳定优于单 Agent，且其他关键质量指标无不可接受退化；
- 专业 Agent 的独立上下文和权限确实减少无关信息或越权，不只是不同 Prompt 名称；
- Reviewer 消融相较完整方案出现可重复的冲突漏检或无依据结论增加；
- 延迟与成本增量有可解释的质量收益，并对简单任务通过路由减少调用。

若多轮评估显示以下情形，则降级架构而不是维护“为了 Multi-Agent 而 Multi-Agent”的实现：

- 简单任务：默认路由到单工具或单 Agent；
- 多源任务中完整 Multi-Agent 对质量无稳定改善：保留单 Agent 编排，将专业模块降为确定性工具/子流程；
- Reviewer 无独立增益：将有效规则下沉为确定性验证层，移除多余 LLM 调用；
- 成本或 P95 延迟超过后续确认的作品集演示预算：限制并行分支、模型调用、补查次数或使用更小模型；
- 合成数据无法支撑可信比较：停止架构扩张，优先补足 Case 设计和数据真实性。

## 9. Phase 1 完成记录

Phase 1 的第一小步应把已覆盖全部 5 个 Golden Case 的共享逻辑契约转换为最小关系模型，并用 PP-G-001、PP-G-003、PP-G-005 分别复核其能表达正常多源诊断、测量异常和证据不足；第一份可重建合成数据 Seed 仍只实现 PP-G-001。暂不创建 LangGraph 或 Agent。

### 9.1 当前进度

- 最小关系模型：`Verified`；已建立 `runtime`/`evaluation` 隔离及 12 张当前必需的表。
- PP-G-001 Seed：`Implemented`；仅重建本 Case 的稳定 ID，不清空其他数据。
- PP-G-003/005：已从 Schema 复核推进为可重建事件级 Seed；PP-G-003 固定 `diagnose_only/HITL=false`，PP-G-005 首轮固定不进入 HITL。
- 数据库真实验证：2026-08-27 使用隔离的临时 PostgreSQL 16 容器执行迁移、连续两次 Seed 和验证 SQL，均通过。
- 本地开发数据库：已在本机 PostgreSQL 18 中创建独立 `productpulse_dev`；迁移、Seed 与校验均带数据库名守卫，禁止误用其他项目数据库。
- 最小只读链路：三个 Repository、确定性 Tool 和按来源分离的 FastAPI 接口已实现。
- 验证范围：`26 passed`，覆盖数据库名保护、确定性指标、三类工具、只读权限、Golden 隔离、API、UTC、事件别名和 Case 快照隔离；Ruff 与依赖检查通过。
- 上述 `Verified` 仅表示 PP-G-001/003/005 合成数据范围内的 Phase 1 能力，不代表 PP-G-002/004、生产数据或完整项目已验证。

## 10. Phase 2 当前进度

- Single-Agent 的任务、模型调用和最终诊断输出协议：`Implemented`。
- 顺序按需工具调用、证据引用校验、`diagnose_only` 护栏和预算终止：`Implemented`，离线 dry-run 已验证。
- PostgreSQL `agent_runs`/`agent_steps` 与最小权限 Trace Writer：`Verified`（当前 dry-run 范围）。
- PP-G-002/004 事件级 Seed 已补齐；当前五 Case 共 299,080 条事件级合成数据，均可独立重建和校验。
- PP-G-001—005 离线管线复核：通过；仅证明工程路径，不计入模型质量结果。
- Prompt `single-agent-v0.2`、Provider 无关结构化客户端边界和最多两次瞬时错误重试：`Implemented`。
- Evaluator-only 数据库角色、确定性评分与 JSON 结果导出：`Implemented`；语义质量仍需人工/独立 Judge。
- OpenAI Responses API Adapter、严格输出 Schema、Luna/Sol 固定价格快照、共享 `$1.00` 批次成本断路器和受控执行脚本：`Implemented`，离线测试已验证。
- 验证范围：`59 passed`，Ruff、五 Case Seed 校验及 Trace/Evaluator 权限 SQL 通过。
- 真实基线：Luna 冒烟 + Sol 五 Case 共 12 次成功调用、无重试，总估算成本 `$0.2196056`；Sol 1/5 全确定性通过，5/5 人工 Top-1/正确克制可接受，4/5 HITL 正确。
- 主要失败：四个复杂 Case 漏选 Feedback；PP-G-005 在证据不足时提前触发 HITL。结果已固定在 `artifacts/evaluation/baseline/phase2-single-agent-v0.1-20260828/`，没有删除失败 Case。
- Phase 2 整体状态：`Verified`（首版合成数据与指定模型配置范围）；允许下一轮进入 Phase 3。

## 11. Phase 3 完成记录

- Python 运行环境升级为 3.13，项目支持范围冻结为 3.11—3.13；使用 LangGraph 1.2 与 PostgreSQL Checkpoint 3.x。
- Coordinator、三个专业调查节点、并行 fan-out/fan-in、结构化部分失败和最小上下文：`Verified`。
- `runtime_checkpoint` schema、`productpulse_checkpoint_writer` 角色和四张 LangGraph 持久化表：`Verified`；与业务数据、Golden 真值隔离。
- PP-G-001/003/005 真实数据链路分别返回 7/4/5 条证据并保存可读取终态；测试 thread 已清理。
- 全量验证为 `68 passed`，Ruff 通过；仅证明 Phase 3 编排、隔离与恢复底座，不代表诊断质量已经优于 Single Agent。
- Phase 2 冻结基线未修改；Phase 4 将实现 Evidence Reviewer、有限补查、Planner、Interrupt/HITL 和 Mock 幂等写入。
