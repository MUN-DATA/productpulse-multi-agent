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
- 处理：正式结果保留；新增通用证据角色门禁。默认 No-Reviewer 路径将误放在 support 的
  `counter_evidence` 移出正向引用：同范围信号归入 `contradict`，明确不相交范围归入 `scope_gap`，
  并在 Graph State 记录修正；Single Agent 与实验 Reviewer 路径遇到同类违约时 fail closed。原输出
  Schema 和冻结结果不改写。
- 状态：`Implemented / Offline Verified`；同类问题在独立留出 PP-H-004 的复现已转成不含留出真值
  的开发回归测试，原 PP-H 结果保持冻结；全量回归 `220 passed`。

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

## PP-ISSUE-022：并发审批可越过“先查后写”的幂等检查

- 发现阶段：Phase 7 后可靠性增强，审批故障窗口核查。
- 现象：原实现先按 `thread_id` 查询审批，再插入决策。两个并发请求可能同时查询到空结果；其中
  一个成功提交后，另一个依赖唯一约束失败。数据不会产生两条决策，但相同审批无法稳定返回幂等
  成功，冲突审批也只暴露底层数据库异常。
- 影响：串行重放测试全部通过仍不足以证明并发行为；客户端可能把可安全重放的请求误判为系统故障，
  审计层也无法给出明确的冲突语义。
- 处理：在审批事务内按 `thread_id` 获取 PostgreSQL transaction-scoped advisory lock，再执行现有
  查询、冲突比较、Mock 写入和审批写入。不同 thread 不互相阻塞；同一 thread 的相同请求返回一个
  `created=true` 和一个 `created=false`，冲突请求只保留一个决定并以领域错误拒绝另一个。
- 状态：`Verified（本地 PostgreSQL 故障注入范围）`；并发相同/冲突审批、跨进程恢复、提交后响应
  丢失及提交后 Checkpoint 前退出均通过，项目全量测试 `195 passed`。不据此宣称分布式
  exactly-once 或生产 SLA。

## PP-ISSUE-023：留出 Runner 未在模型调用前验证数据库 Snapshot

- 发现阶段：PP-H 独立留出集首次付费执行。
- 现象：`.env` 指向本机 5432 的同名 `productpulse_dev`，新留出 Seed 位于 Docker 55432；Runner
  通过数据库名称保护后才在逐 Case 加载时发现 Investigation 缺失。
- 影响：24 个预定 Single Agent 运行均在模型调用前失败，费用为 `$0`。失败记录完整保留在
  `artifacts/evaluation/local/holdout-v0.1/single_agent/20260913T131523749255Z/`，不进入质量结果。
- 处理：付费 Client 创建前逐项验证 Runtime Investigation、Evaluator Golden Case 和 Manifest
  Snapshot 三方一致；任一缺失或版本不符时整批 fail-fast，不再生成逐 Case 假运行。
- 状态：`Verified（确定性与 PostgreSQL 预检范围）`；修复后在 55432 专属数据库完成预检，真实
  付费复跑使用显式 `DATABASE_URL` 覆盖，不修改 `.env`。

## PP-ISSUE-024：实验草案 HITL 仍被模型 action_ready 间接控制

- 发现阶段：PP-H 独立留出集 No-Reviewer 三次重复评估。
- 现象：PP-H-002 第三次运行完整获取行为、反馈与变更证据，也生成了具体 2×2 因子实验，却输出
  `requires_human_approval=false`；同 Case 前两次为 true。
- 影响：No-Reviewer 确定性门槛由 24/24 降为 23/24。诊断和实验文本正确并不能弥补治理路径错误：
  若不进入 Interrupt，产品经理无法审批草案。
- 根因判断：`draft_issue` 已有更强的确定性审批兜底，但 `draft_experiment` 仍会受模型生成的
  `action_ready` 影响，因此相同输入存在 HITL false negative。
- 处理：保留原始失败，不在 PP-H-001—008 上调参。`deterministic-approval-v0.2` 现将实验草案的
  结构完整性与明确阻断缺口分开：No-Reviewer 的完整、无阻断草案必须进入审批，模型
  `action_ready` 仅为建议；Reviewer 补查耗尽后仍未就绪的草案继续阻断。
- 状态：`Implemented / Offline Verified`；新的通用开发回归覆盖 false readiness、明确阻断缺口和
  不完整草案，全量回归 `220 passed`。未执行付费复验，当前留出结果保持冻结。

## PP-ISSUE-025：Seed 与 Python 的小数舍入顺序不一致

- 发现阶段：PP-H2 第一阶段 216-run Mock 首次执行。
- 现象：SQL 校验的行数与事件数均正确，但 `BehaviorTool` 在 PP-H2-001/002 复算时报告存储指标与
  确定性计算不一致；差异只有 `1e-8`。
- 根因：Seed 从未舍入的两个比率直接计算绝对/相对 delta；Python `compare_rates` 先分别量化两个
  rate 到 8 位，再计算 delta。分母不能整除时，两种顺序产生末位差异。
- 处理：SQL 改为与 Python 相同的两阶段舍入，再重建 65,904 条事件与 72 个规格；保留首次 Mock
  失败日志，不把“插入成功”当作工具可用证明。
- 状态：`Verified`；72 个行为规格全部通过事件级复算，PP-H2 SQL 与数据库集成门禁通过。

## PP-ISSUE-026：工作流 Case-run 被误称为模型调用

- 发现阶段：PP-H2 重复评估预算设计。
- 现象：旧 PP-H v0.1 预检字段 `planned_model_calls=48` 实际计算的是 8 Case × 2 方案 × 3 次，
  没有反映 Single Agent 每次包含“选工具 + 诊断”两次模型调用。
- 影响：历史实际 Token 与成本仍准确，但预检字段会低估 Provider 请求次数，无法解释重试上限和
  多 Agent 专业节点调用量。
- 处理：旧 PP-H 资产保持只读；PP-H2 分别报告 216 个 workflow case-run、324 次无重试基础模型
  调用、648 次 retry-bounded Provider attempt 上限、324 次专业 Agent 调用和 648 次工具调用。
- 状态：`Verified（PP-H2 预检与 Mock 范围）`；正式批次将以实际 attempt 计数覆盖估算。

## PP-ISSUE-027：SDK 隐式重试未纳入 Provider attempt 上限

- 发现阶段：PP-H2正式评测前可信度审查，未产生付费调用。
- 处理：SDK重试关闭；Manifest构造唯一应用层重试；真实SDK+本地Mock HTTP验证503仅两次请求。
  无usage请求记为费用未知，并按预留额占用预算，不再假设免费。
- 状态：`Verified（离线 / PostgreSQL）`；未知账单和远端取消仍需披露，不能保证绝对Provider账单封顶。

## PP-ISSUE-028：治理前输出混入修正结果，readiness 被误当审批判断

- 处理：原始Provider文本、完整原始结构、未经治理的pre投影及最终报告分别保留；Packet支持三阶段。
  No-Reviewer的advisory action_ready不再映射为模型HITL决定，raw/pre HITL及完整门禁为N/A。
- 状态：`Verified（离线 / PostgreSQL）`；没有改变Prompt或业务审批规则，没有新Sol质量成绩。

## PP-ISSUE-029：工程失败排除在质量分母之外且此前调用 usage 丢失

- 处理：所有结果统一RunRecord，计划分母固定每方案108；追加式fsync请求账本先于输出校验，
  保留选工具成功后诊断失败、空输出、非法引用及后续数据库/Trace失败之前的调用。
  账本持久化失败立即停止批次；三次失败不计为稳定完成。
- 状态：`Verified（离线 / PostgreSQL）`；原始失败、已知费用与未知usage预留分别保留。

## PP-ISSUE-030：冻结执行依赖不完整且单次费用额度等于方案额度

- 处理：冻结106项资产、Python及完整依赖版本；单次统一$0.50，与方案/总批次预留分离；
  Client重试、Provider超时/输出限制和工作流deadline/Token/步数从Manifest绑定。
- 状态：`Verified（离线 / PostgreSQL）`；方案必须串行，衔接预算使用batch_budget_accounted_usd。

## PP-ISSUE-031：同一 Evidence ID 多次角色引用被静默覆盖

- 处理：角色保存为逐引用列表，保留先错误support后正确contradict的两次引用；scope-gap审计
  不覆盖另一假设的角色。语义相关性仍单独复核，不修改Golden真值。
- 状态：`Verified（离线 / PostgreSQL）`；全部五项修复后全量251项通过，216次新零费用结构Mock
  另存readiness-repaired，旧Mock及PP-H历史结果不覆盖。

## 记录规则

### PP-ISSUE-035：微调候选对上游排除关系的表达泛化不稳定

- 状态：`Verified`（问题定位，未修复）。clean-base候选Hard Dev上游反证1/12正确；
  固定权重、范围和时间，只换成训练句式后12/12正确；正向对照保持12/12。
- 96次开发诊断显示假设表达交互：单一命题并未改善原反证，不能预设两阶段分类更优。
- 数据四类各256条，但1024条仅使用20种训练表述模板；家族数量不能当语言结构多样性。
- 训练侧多样关系配对修复为`Planned`，本轮未训练、未改真值、未进入冻结测试。
- 详细证据与限制：`docs/FINE_TUNING_ROOT_CAUSE.zh-CN.md`。

### 2026-11-20 微调审计补充

- **PP-ISSUE-032：合成 limitations 暴露标签捷径。** `Verified`（问题复现）：训练集文本查表可在
  Dev 达到 192/192；固定 v2 的移除字段消融让 Dev F1 从 0.9845 降至 0.8503。
  Hard Dev contradict Recall 保持 0.50。训练侧去提示修复 `Planned`，没有宣称已解决模型质量。
- **PP-ISSUE-033：类别平衡回放不等于家族覆盖。** `Verified`（审计）：256 条回放仅覆盖
  22/64 家族；D4/D5 共 256 条增强的原 D2 来源已用 sidecar 恢复。家族均衡重训 `Planned`。
- **PP-ISSUE-034：当前全量验证存在环境/冻结阻断。** 158 passed / 112 failed；本机 PostgreSQL
  5432 拒绝连接，另有 PP-H2 frozen execution dependency 缺失。未重冻旧资产，未改数据库服务；
  恢复全量验证 `Deferred`。微调专项 19 passed，不代替全量通过。

详细命令、真实 adapter 检查、576 次运行及限制见
`docs/FINE_TUNING_AUDIT_EXPERIMENT.zh-CN.md`。

以后发现以下问题时必须在当轮主动告知用户，并追加本文件：

- 真实运行与自动测试结果不一致；
- 自动评分通过但人工语义复核失败；
- 成本、延迟、路由、HITL 或副作用明显退化；
- 需要改变已冻结的 Prompt、Schema、规则或数据版本；
- 修复可能过拟合单个 Golden Case；
- 工程故障影响真实评估的有效性。

### 2026-11-23 本地训练超时

- **PP-ISSUE-035：时限未覆盖末尾验证，单次末尾保存导致无可用权重。** 问题Verified：
  v3-repeats首seed日志到174步，最终验证期间触发1800秒TimeoutExpired；adapter目录仅配置。
  原save_every=180，MLX在最终更新之前验证，未保存权重；该失败不是分类质量失败。
- 修复Implemented，完整运行验证In Progress：新增独立超时修复入口与目录，训练上限3600秒，
  每30步保存权重，正式推理必须校验完整180步权重；数据/Prompt/训练更新数不变。
  原失败保留，中间权重不冒充完整优化器断点，不自动选择checkpoint或重试。
- 87项相关测试通过，含配置差异、残缺权重拒绝及超时后不得推理；新批次已启动。
  尚未宣称两seed或冻结测试成功，详见FINE_TUNING_V3_STABILITY_HOLDOUT.zh-CN.md。


## 2026-12-18 GitHub 同步前回归

- 本地微调与结构化审阅专项 167 passed；完整本地回归 414 passed、15 failed。
- 13 项失败来自本机缺少 PP-H/PP-H2 专用数据或迁移，2 项来自 PP-H2 冻结清单预检拒绝当前代码依赖。原冻结资产和结果保留，真实 PP-H2 评估仍待执行门禁通过。
- 干净文件副本中的 10 项微调测试依赖本地忽略的历史训练目录。CI 明确排除这十项测试，本地拥有相应资产时仍可通过完整命令运行。冻结的三个实验脚本仅在 CI 免除 E501 行长限制，源码哈希保持。
- 此次同步为当前开发状态备份。CI 全量绿色状态尚未证实。


### 2026-12-18 修复与复验

- 确认 `productpulse_dev` 中两套留出快照与迁移 016 缺失后，从原始 SQL 重建，执行两份 SQL 校验。其他数据库未操作。
- 将 PP-H2 的只读计划计算与严格运行预检分开。预算预览输出固定运行数和 `frozen_assets_verified=false`，拒绝未指定执行参数的付费调用。真正执行前仍强制校验历史锁、环境、数据库和费用授权。
- 原 PP-H2 清单、Seed、Golden、历史评估数据及冻结锁保持原样。新增回归覆盖文件哈希漂移以及执行预检失败时禁止进入模型配置。当前 PP-H2 正式评估仍受历史冻结环境和代码漂移门禁约束。
- 本地全量 `python -m pytest --tb=short` 为 **431 passed**。在复制出的干净源码目录中，按 CI 同样的十个本地训练资产测试排除条件执行，为 **421 passed, 10 deselected**。Ruff 与 `git diff --check` 通过。保留一次依赖弃用提示。
