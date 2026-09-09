# ProductPulse 工程问题与优化记录

本文件记录运行、评估和人工复核中发现的问题。原始失败结果不得删除或覆盖；修复后的版本必须
使用新版本号，并分别记录离线验证与真实模型复验状态。

## PP-ISSUE-001：严格 Structured Outputs Schema 含可选属性

- 发现阶段：Phase 4 v0.1 首次付费批次。
- 现象：PP-G-001—005 均在模型生成前返回 `BadRequestError`。
- 根因：Pydantic 默认值导致 `blocks_requested_action` 和 `follow_up_requests` 未进入 JSON
  Schema 的 `required`，不满足 OpenAI 严格 Structured Outputs 对对象属性的约束。
- 影响：首批五次请求全部工程失败；API 估算成本为 `$0`，不能计为模型质量结果。
- 修复：将字段改为显式必填；增加递归检查所有对象 `required == properties` 的回归测试。
- 状态：`Verified`；修复后 Sol 五 Case 成功执行。
- 原始证据：`artifacts/evaluation/phase4-multi-agent/20260828T072106338621Z/`。

## PP-ISSUE-002：真实但窄范围的问题被排在主要异常候选之前

- 发现阶段：Phase 4 Multi-Agent v0.1 人工复核。
- 现象：PP-G-004 正确识别 reminder 配置更能解释广泛 D1 留存下降，也正确判断崩溃仅影响约
  2% 的低内存旧设备，但最终列表先输出局部崩溃，人工 Top-1 因此为失败。
- 根因：v0.1 的假设契约只有 `confidence` 和列表顺序，没有分离“证据可信度”“主指标解释力”
  和“主要群体覆盖”。模型按显著性/真实性先写，不等于按业务异常解释力排序。
- 影响：v0.1 确定性门槛仍为 5/5，但人工 Top-1 仅为 4/5；证明自动完整性评分不能代替语义排序复核。
- 修复版本：Reviewer `multi-agent-reviewer-v0.2`。
- 修复内容：
  - 每个假设新增 `relationship_to_primary_anomaly`；
  - 新增 `scope_alignment`、`metric_alignment` 和 `rank_rationale`；
  - `action_ready=true` 时必须恰好有一个 `primary_candidate`；
  - 普通 Python 排序器按主要异常关系、指标解释力和群体覆盖排序，再映射到公共输出 Schema；
  - 增加“high-confidence 窄范围高声量问题 vs medium-confidence 广泛主因”的通用回归测试。
- 当前状态：`Verified（v0.3 五 Case Candidate 范围）`；v0.2 的排序修复方向由 v0.3 真实批次
  复验，PP-G-004 Top-1 已改为广泛 reminder 配置候选。
- 防过拟合说明：代码中没有 reminder、crash 或 PP-G-004 特定 ID/关键词。
- 原始证据：`artifacts/evaluation/phase4-multi-agent/20260828T072200078185Z/`。

## PP-ISSUE-003：Phase 4 导出记录沿用了 Single-Agent 默认 approach

- 发现阶段：Phase 5 正式评估协议冻结。
- 现象：Phase 4 v0.1 的文件路径、文件名和 Prompt 均为 Multi-Agent，但 JSON 记录中的
  `approach` 因 `BaselineEvaluationRecord` 默认值而写成 `single_agent`。
- 影响：不影响模型输出、确定性评分、成本和人工复核；若直接按 `approach` 自动聚合，会把
  Phase 4 结果错误归入 Single-Agent。
- 处理：冻结的 v0.1 artifact 不回写；将 `approach` 改为新导出必须显式提供，Phase 2/4
  脚本分别显式写入 `single_agent` 与 `multi_agent`。Phase 5 不按错误元数据聚合旧记录。
- 当前状态：`Verified`；Phase 5 当前全量 `151 passed`，新导出缺少显式 `approach` 时会在构造期失败。

## PP-ISSUE-004：付费结构化响应校验失败时丢失 Run 级用量与原始输出

- 发现阶段：Phase 5 Reviewer v0.2 Candidate，PP-G-002。
- 现象：Provider 已返回并由会话 Guard 计费，但 `ReviewDraft` Pydantic 校验失败后，Runner 只记录
  `ValidationError`，数据库 Run 的 Token/成本为 0，脚本也没有保存原始无效输出。
- 根因：Adapter 在收到响应后先结算 Guard，再直接执行本地校验；校验异常没有携带 `ModelUsage`
  与原始文本，因而上层无法记录这次已计费失败。
- 影响：本批次总成本仍准确为 `$0.277676`，但 PP-G-002 Token 明细和原始输出无法恢复；其成本
  只能由总额差推算为约 `$0.053592`。
- 修复：新增 `StructuredOutputValidationError`，携带 usage 与 raw output；Single/Multi Runner 在失败
  Trace 中消费已计费用量；Phase 5 脚本保存 `invalid-<case>.json`。
- 当前状态：`Verified（离线测试范围）`；历史失败保持原样，需在未来真实失败中验证观测链路。

## PP-ISSUE-005：Reviewer v0.2 Candidate 未通过五 Case 门禁

- 发现阶段：Phase 5 Reviewer v0.2 Candidate。
- 结果：PP-G-004 Top-1 排序已修复；PP-G-001/003/004 确定性通过；PP-G-002 因无支持证据的
  medium/high hypothesis 被拒绝；PP-G-005 漏引 `behavior:segment:005`，必要证据覆盖为 0.8。
- 影响：全五 Case 确定性仅 3/5，v0.2 不能冻结为正式比较候选；已完成的四个 Case 人工
  Top-1/正确克制为 4/4，但不得替代五 Case 完成率。
- 修复要求：使用通用证据义务，不得加入 Case 专属关键词，并以新版本和新授权重跑。
- 修复候选：Reviewer `multi-agent-reviewer-v0.3` 要求每个输出假设至少引用一条真实支持证据；
  当范围或指标匹配参与候选判断/排序时，必须引用相应行为分群、Cohort 或漏斗证据。严格 Schema、
  Prompt 和回归测试均为通用规则，不含 Case ID 或具体业务关键词。
- 修复候选状态：`Verified（五 Case Candidate 范围）`。
- 原始证据：`artifacts/evaluation/phase5-multi-agent-candidate/20260903T024050543050Z/`。

v0.3 真实复验结果：五 Case 工程与确定性门槛均为 5/5，PP-G-002 不再出现无支持证据假设，
PP-G-005 必要证据覆盖恢复为 100%。

## PP-ISSUE-006：Candidate 文件名和 Run ID 硬编码为 v0.2

- 发现阶段：Phase 5 Reviewer v0.3 Candidate。
- 现象：JSON 内容和 manifest 正确记录 Prompt v0.3，但文件名及数据库 run_id 仍含 `v0.2`。
- 影响：不影响模型输出与评分，但可能造成 artifact 自动发现和 Trace 归类错误。
- 处理：原始批次不重命名；脚本改为从 `REVIEWER_PROMPT_VERSION` 派生版本标签。
- 状态：`Implemented`；等待未来批次验证。

## PP-ISSUE-007：无新增证据仍执行第二轮 Reviewer

- 发现阶段：Phase 5 Reviewer v0.3 Candidate 节点 Trace。
- 现象：五 Case 全部请求一次补查；`NoAdditionalEvidenceFollowUpExecutor` 返回空列表后，图仍无条件
  回到 Reviewer。PP-G-001/003/004 的补查是非阻塞的，也产生了第二次付费调用。
- 影响：v0.3 成本 `$0.489188`、P50 54,253 ms；相对 Phase 4 v0.1 分别约增加 31.8% 和
  46.8%。第二轮是否带来等价质量收益尚未证明。
- 处理：冻结 `follow-up-routing-v0.1`。只有补查产生新 Evidence ID 才返回 Reviewer；零新增或
  重复证据时，非阻塞请求沿用首轮报告进入审批，阻塞请求保持证据不足并结束。
- 状态：`Verified（离线与 PostgreSQL 回归范围）`；正式付费比较仍需确认减少 Reviewer 调用
  没有带来语义质量退化。

## PP-ISSUE-008：Evidence role 必须相对具体假设判断

- 发现阶段：Phase 5 Reviewer v0.3 Candidate 人工复核。
- 现象：PP-G-004 的 `behavior:counter:004` 被放入主要 reminder 假设的反驳列表；该证据实际支持
  reminder 解释，同时可作为局部崩溃解释总体下降的反证。
- 影响：引用 ID 可用性仍为 100%，说明确定性 citation availability 不能代替 evidence entailment
  与 hypothesis-relative role 的人工/独立复核。
- 状态：`Observed`；本轮不继续针对同五个开发 Case 调 Prompt，留待扩展 Case 检查可重复性。
- 原始证据：`artifacts/evaluation/phase5-multi-agent-candidate/20260903T031035113137Z/`。

## PP-ISSUE-009：扩展 Seed 的指标事件发生跨规格叠加

- 发现阶段：Phase 5 PP-G-006—010 首次工具层复算。
- 现象：SQL 成功插入，但 `BehaviorTool` 拒绝 `behavior:funnel:006`，因为同一快照内多个分析规格
  复用了相同事件名，事件聚合将不同规格的数据叠加。
- 影响：证明“Seed 成功执行”不等于“指标可重建”；若只检查行数会把错误数据纳入评估。
- 处理：事件名在存储层附加稳定 `spec_id`，每项分析使用隔离的 numerator/denominator 事件；
  重新 Seed 后由 Repository 和 Tool 逐 Case 复算。
- 状态：`Verified`；PP-G-006—010 SQL 校验、证据集合和全量集成测试均通过。

## PP-ISSUE-010：重试耗尽只保留最后一次失败的用量

- 发现阶段：Phase 5 工程可靠性 PP-R-005。
- 现象：临时模型错误在最大尝试次数耗尽时直接抛出最后一个 `TransientModelError`，前序失败调用
  的 Token 和成本未随异常上报。
- 影响：Run 总成本可能被低估，进而破坏成本预算、评估报告和告警准确性。
- 处理：新增 `RetryExhaustedError`，携带全部尝试聚合后的 `ModelUsage` 和 `attempt_count`；非临时
  错误仍禁止重试。
- 状态：`Verified（确定性故障注入范围）`；两次失败严格停止且聚合用量测试通过。

## PP-ISSUE-011：可重建 Seed 与历史 Agent Run 外键冲突

- 发现阶段：Phase 5 十 Case 统一 Seed 重放。
- 现象：旧 Seed 先删除 `runtime.investigations`，但 Phase 2—5 历史 `agent_runs` 已通过外键引用
  Investigation，PostgreSQL 拒绝删除。
- 影响：单独新增 Case 可以成功，但仓库无法在保留评估审计证据的数据库中重复执行统一 Seed；
  若通过删除历史 Run 绕过，会违反失败结果和 Trace 保留规则。
- 处理：Seed 只删除并重建对应 Golden 与业务快照，Investigation 使用固定 ID 的
  `ON CONFLICT DO NOTHING`；历史 Agent Run 保持不变。
- 状态：`Verified`；统一入口成功重建 PP-G-001—020，随后全部 SQL 校验与 151 项测试通过。

## PP-ISSUE-012：正式评估单次预算与整批预算语义不清

- 发现阶段：Phase 5 正式二十 Case 三方案离线预检。
- 现象：仅在 Run 契约中记录 `$1.00` 上限，无法区分它是单次 Run 上限还是包含 30 次运行的
  整批上限。
- 影响：即使每次运行都合规，批量执行仍可能累计到用户未授权的费用；报告也可能错误表述预算口径。
- 处理：正式预检同时冻结 `run_budget.max_cost_usd` 与 `batch_max_cost_usd`，输出中分别展示；未来
  付费 Runner 必须使用跨全部 Case 和方案共享的 Session Cost Guard 执行整批硬熔断。
- 状态：`Verified`；Runner 要求 `--authorized-max-cost-usd`，不得超过本地
  `PRODUCTPULSE_MAX_COST_USD`，并使用进程级 Session Cost Guard。四个正式批次总成本
  `$3.054724`，低于用户授权的 `$4.00` 上限。

## PP-ISSUE-013：消融方案无法以真实身份写入 Trace

- 发现阶段：Phase 5 四方案正式 Runner 设计。
- 现象：`runtime.agent_runs.approach` 和 `PostgresTraceRepository` 只允许 `single_agent`、
  `multi_agent`；Direct LLM 与 No-Reviewer 若复用旧值会污染分组统计。
- 影响：正式报告无法可信地区分 Sanity Check、主要 Baseline、完整图和消融图。
- 处理：迁移 012 将 Trace 身份扩展为四个固定枚举，代码拒绝其他值，并加入真实 PostgreSQL
  写入/读取/清理测试。
- 状态：`Verified`；Direct LLM 和 No-Reviewer 均以独立 approach 保存 Trace。

## PP-ISSUE-014：Reviewer 在 PP-G-007 将具体根因降级为宽泛漏斗定位

- 发现阶段：Phase 5 二十 Case 四方案正式盲审。
- 现象：Reviewer 输入已包含“CA/NY 免税商品重复附加费”具体候选，且行为、反馈、配置证据一致；
  完整 Multi-Agent 输出却先列“问题发生在地址页到订单提交之间”，把具体税费根因排第二。
- 影响：Multi-Agent 盲审 Top-1 为 `19/20`；Single Agent 与 No-Reviewer 均为 `20/20`。
- 根因判断：Reviewer 将“漏斗位置确定性”错误当作“根因解释力”，说明当前排序特征仍无法稳定
  区分诊断范围与可行动根因。
- 处理：保留原始结果，不在同一正式套件上继续调 Prompt；Reviewer v0.3 降为实验分支。
- 状态：`Observed / Deferred`；未来只有在新增开发集、独立留出集和付费授权下才能重设计复验。

## PP-ISSUE-015：Reviewer 路径造成六个 actionable Case 的 HITL false negative

- 发现阶段：Phase 5 二十 Case四方案正式评估。
- 现象：完整 Multi-Agent 在 PP-G-007、009、013、015、016、017 将
  `requires_human_approval` 错设为 false；这些任务的 `requested_action` 均要求形成 Issue 或实验草案。
- 对比：No-Reviewer 仅 PP-G-017 出现同类错误；Single Agent 主要问题反而是在证据不足 Case
  PP-G-005/010 提前触发 HITL。
- 影响：完整 Multi-Agent 即使来源与必要证据覆盖均为 100%，确定性门槛也只有 `14/20`。若用于
  真实写入流程，false negative 会绕开应有审批，是比文本排序更严重的治理缺陷。
- 处理：下一阶段将 HITL 资格从 LLM 输出下沉为确定性 requested-action/证据状态规则；LLM 只描述
  审批原因，不决定是否需要审批。
- 状态：`Implemented / Offline Verified`；`deterministic-approval-v0.1` 已使 Mock Issue 不受模型
  `action_ready` false negative 影响，同时保留阻断性实验缺口；173 项全量测试通过。正式付费
  结果保持冻结，不用新规则回写历史分数。

## PP-ISSUE-016：稳定范围证据被错误用作未覆盖范围异常的正向支持

- 发现阶段：Phase 5 PP-G-020 盲审。
- 现象：Single Agent 与 No-Reviewer 都用 Web 指标稳定的证据，正向支持“异常可能仅发生于
  iOS/Android”。该证据只证明 Web 未复现和移动端存在数据缺口，不能证明移动端真的异常。
- 影响：Top-1 和决策仍正确，记为轻微 evidence entailment 问题；再次说明“Evidence ID 存在”
  不等于“证据角色正确”。
- 处理：正式结果保留；未来确定性检查应区分 `support`、`contradict` 与 `scope_gap`，不把缺口证据
  当作正向支持。
- 状态：`Observed / Deferred`。

## PP-ISSUE-017：多分支 Feedback Seed 的时间字面量被 PostgreSQL 推断为 text

- 发现阶段：Phase 6 PP-O-001—003 首次 Seed。
- 现象：`INSERT ... SELECT ... UNION ALL` 的首个分支未显式转换时间字面量，PostgreSQL 将整列推断
  为 `text`，最终无法写入 `timestamptz`；事务因此完整回滚，后续门禁也正确报告 Case 缺失。
- 影响：首次 Seed 没有落下半成品，但需求机会数据尚不可用。
- 处理：所有 UNION 分支的 `observed_at`、`collected_at` 首列显式转换为 `timestamptz`，重跑
  Seed 后验证 1,575 条反馈、Golden/runtime 双向权限隔离及完整信号复算。
- 状态：`Verified`；失败事务无残留，修正后数据库校验和端到端测试通过。

## PP-ISSUE-018：PostgreSQL 18 Docker volume 挂载路径已变化

- 发现阶段：Phase 7 首次从零执行 Docker Compose。
- 现象：数据库容器在初始化前退出。PostgreSQL 18 官方镜像改用按主版本分层的数据目录，继续把
  volume 挂在 `/var/lib/postgresql/data` 会被入口脚本拒绝。
- 影响：本机已有 PostgreSQL 验证不受影响，但陌生环境无法按 README 一键启动。
- 处理：将项目专属命名 volume 挂到 `/var/lib/postgresql`，删除仅由本次失败创建且未完成初始化的
  `productpulse_multi_agent_postgres` volume，然后重新从空卷执行迁移和 Seed。
- 状态：`Verified`；修正挂载路径后容器已进入初始化脚本，旧路径问题不再出现。

## PP-ISSUE-019：PostgreSQL 容器初始化阶段尚未开放 TCP

- 发现阶段：Phase 7 第二次从零执行 Docker Compose。
- 现象：数据库集群已成功创建，但 `docker-entrypoint-initdb.d` 执行期间仅监听 Unix socket；脚本
  强制连接 `127.0.0.1`，得到 connection refused。
- 影响：所有迁移在执行前停止，API 不会在空数据库上错误启动。
- 处理：初始化脚本改用官方入口阶段支持的 `psql --username --dbname` socket 连接，不在此阶段
  构造 TCP URL。
- 状态：`Verified`；迁移和全部 Seed 已在空 volume 中执行完成。

## PP-ISSUE-020：数据库 healthcheck 在临时初始化服务阶段过早成功

- 发现阶段：Phase 7 第三次从零执行 Docker Compose。
- 现象：PostgreSQL 入口脚本执行迁移时会启动临时 socket 服务；原 healthcheck 未指定 host，提前
  报告 healthy。API 随即连接容器 TCP 地址，恰逢数据库完成初始化并重启，因此 connection refused。
- 影响：数据已经正确初始化，但 API 首次启动退出，需要人工重启，不满足一键启动。
- 处理：数据库 healthcheck 强制检查 `127.0.0.1` TCP，只有最终 PostgreSQL 服务监听网络后 API
  才能启动。
- 状态：`Verified`；第四次空卷启动中数据库和 API 均一次达到 healthy，Demo Smoke 通过。

## PP-ISSUE-021：Docker 镜像遗漏冻结评估产物

- 发现阶段：Phase 7 容器内全量测试。
- 现象：API 与 Demo Smoke 已成功，但 190 项测试中有 2 项盲审测试找不到 Phase 5 冻结 JSON；
  Dockerfile 只复制了代码、测试和 evaluation 目录，没有复制 `artifacts/evaluation`。
- 影响：线上 API 功能不受影响，但镜像无法独立复现正式评估相关测试，交付证据不完整。
- 处理：把已脱敏、已纳入 Git 的冻结 `artifacts` 复制进镜像；`.dockerignore` 继续排除 local/tmp。
- 状态：`Verified`；重建仅 API 镜像后容器内全量测试 `190 passed`。

## 记录规则

以后发现以下问题时必须在当轮主动告知用户，并追加本文件：

- 真实运行与自动测试结果不一致；
- 自动评分通过但人工语义复核失败；
- 成本、延迟、路由、HITL 或副作用明显退化；
- 需要改变已冻结的 Prompt、Schema、规则或数据版本；
- 修复可能过拟合单个 Golden Case；
- 工程故障影响真实评估的有效性。
