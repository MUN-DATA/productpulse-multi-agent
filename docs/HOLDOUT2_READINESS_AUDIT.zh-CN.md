# PP-H2 正式评测前可信度检查（2026-09-18）

## 结论

初次检查为 `Blocked / Paid Not Run`。数据集建设和现有结构回归通过，不代表正式 Runner 的计数、评分和对照归因
均正确。本轮仅检查并登记缺陷，没有增加框架、工具、案例或修改业务代码，也没有重新冻结资产。
本检查只适用于 ProductPulse；项目一没有检查。

## 修复后结论（同日追加，不覆盖初始发现）

`Verified（离线 / PostgreSQL 评测基础设施） / Paid Not Authorized`。B1—B5 已完成最小修复，
未调整36个案例、Golden、Seed、Prompt或业务治理规则；只在Manifest顶层补充明确的执行预算字段。
正式运行仍需新的明确付费授权，不存在Sol质量成绩。

- B1：SDK `max_retries=0`；应用层重试由Manifest构造。真实SDK配合本地Mock HTTP的503测试确认
  实际两次请求、两条未知usage记录；未知请求按保守预留额占用预算，不能视为免费。
- B2：保存完整原始Provider文本和原始结构（包括readiness与blocking gaps）；pre为未治理投影，
  使用对应原始角色。No-Reviewer原始Schema没有审批决定，raw/pre HITL与完整门禁为N/A，
  不将advisory readiness伪装为审批判断。Packet包含三阶段输出、评分与限制。
- B3：工程失败也保存为统一RunRecord；逐请求fsync账本独立于Trace和输出校验，保留此前调用。
  每方案计划分母108，未记录项单列；三次一致性要求三次均完成，不能把三次失败算作稳定成功。
- B4：冻结106个本地代码/数据/配置资产与Python/完整依赖版本。统一单次`$0.50`，
  与方案/批次预算分开预留；Provider超时75秒、输出最多2600 Token均由Manifest构造，
  共享单次180秒deadline、40000输入/5000输出Token与8步调度限制。
- B5：保留同一Evidence ID的全部角色引用，逐引用评分；scope-gap审计只追加被删除的引用，
  不覆盖别的假设的错误support。逐假设语义相关性仍由复核判断，不修改现有Golden。

修复后验证：全量251项测试通过（专属PostgreSQL、真实进程故障恢复及新故障账本回归）；
Ruff与diff检查通过；216次修复后零费用结构Mock另存
`artifacts/evaluation/holdout-v0.2/readiness-repaired/`，旧Mock及原PP-H不覆盖。
测试收集曾因脚本导入路径失败，已修正测试加载方式；该失败没有模型调用。

剩余边界：超时不能证明远端取消；未知usage需对账，价格及UTF-8预留只是本地保守口径，不是Provider
账单的绝对保证。两个方案必须串行运行，后续批次用上批`batch_budget_accounted_usd`衔接预算，不能用
仅已知usage费用替代。现有CLI不支持十二Case分批或自动恢复跳过，不在本轮扩大功能。

### 本轮修改文件分组

- 适配/取证审计：`app/baseline/openai_client.py`、`app/baseline/tool_registry.py`、
  `app/multi_agent/graph.py`、`app/multi_agent/runtime.py`。取证观察钩子默认为关闭，不改变已有默认业务行为。
- 评测：`app/evaluation/holdout2.py`、`holdout2_execution.py`、`holdout2_preflight.py`、
  `holdout2_scoring.py`、`holdout2_review.py`。
- Runner/冻结：`scripts/run_holdout2_batch.py`、`run_holdout2_mock_batch.py`、`freeze_holdout2_assets.py`。
- 资产：Manifest顶层预算、lock、分阶段Ledger模板及新增`readiness-repaired/`结果。
- 回归：新增`tests/test_holdout2_readiness_repairs.py`（21项）；原230项全部保留。
- 文档：本报告、H2协议/预检报告、README、架构、工程问题记录（PP-ISSUE-027—031）及私有进度。

Case设计、合成事件、Golden、业务Prompt和审批/证据角色治理规则没有修改；其他预存工作区变更保留。

## 通过清单

- 36 Case、两个方案、三次重复、216 workflow case-run 的计划规模一致。
- 32 个已列入锁文件的资产哈希未漂移；Manifest 和 Seed 未改动。
- 现有精确去重、标题近似和推理签名检查零命中。
- 专属 PostgreSQL 55432 的 Runtime / Golden / Manifest / Snapshot 对齐通过。
- Runtime 与 Evaluator 数据库角色权限隔离通过。
- 审批与证据角色修复的现有离线回归通过。
- 已披露 Single Agent fail closed、No-Reviewer 自动修正的策略差异。
- 无 `--execute` 的付费拒绝门禁测试通过；本轮未创建真实付费请求。
- 原 PP-H 历史资产未被本轮覆盖。

## 正式运行阻断项

### B1：SDK 隐式重试不在调用上限与计数中

`app/baseline/openai_client.py` 创建 `OpenAI(api_key=...)`，未关闭 SDK 重试。安装版本的
`openai/_constants.py` 为 `DEFAULT_MAX_RETRIES=2`，同时应用层 `RetryPolicy.max_attempts=2`。
在适用错误下，一次逻辑模型调用最多可能产生六次 HTTP attempt，而非协议中的两次；324 个基础调用
因此不能直接宣称 Provider attempt 上限为 648。SDK 内部请求没有逐次计数或费用预留。

最小修复验收：单一重试控制层；模拟可重试 HTTP 错误，核对实际请求数、attempt 账本、费用预留与超时。
参考：[OpenAI 官方重试限制说明](https://developers.openai.com/api/docs/guides/rate-limits)。

### B2：治理阶段和原始输出语义不一致

`scripts/run_holdout2_batch.py::_run_no_reviewer` 的 `pre_governance_output` 由已经角色修正的
`synthesis` 构造，但 `_scores` 对该阶段仍使用 `raw_roles`，输出与评分不是同一状态。
`_raw_report` 又将 advisory `action_ready` 直接映射为 `requires_human_approval`，两者语义不同。
存储为 `DiagnosisReport` 后还丢失原始 `blocking_evidence_gaps`，不能称为完整原始模型输出。
当前 Review Packet 仅提供最终结果，不支持原始/治理前输出的语义复核。

最小修复验收：保留实际原始结构（包括 readiness 与 blocking gaps），明确三个阶段的边界；各阶段使用
该阶段的角色与审批语义；复核流程支持分阶段评分，不用 readiness 代替模型审批判断。

### B3：失败分母和实际调用/Token 账本不完整

正式 Runner 的异常写入 `outcomes`，但不加入传给 `summarize_holdout2_records` 的 `records`。
因此 approach summary 的工作流数、质量通过率、延迟和重复一致率仅基于非工程失败记录，可能偏高。
如果 Single Agent 的选工具调用成功后诊断失败，异常处理只计异常携带的 usage，漏掉此前成功调用。
NoReviewerSynthesizer 的引用/因果语言校验抛出普通 ValueError，原始付费结果与 usage 不随异常保留。
空结构输出的 ValueError 同样不携带已结算 usage。

最小修复验收：以固定调度账本为分母；成功、治理拒绝、工程失败分层报告；逐 attempt 记录独立于最终输出，
用“第一调用成功、第二调用失败”“结构正确但引用非法”“空输出”等故障测试验证费用与调用数不丢失。

### B4：冻结清单遗漏执行依赖，单次费用预算未固定

H2 Runner 直接导入 `scripts/run_phase5_formal_batch.py` 的 `_client`、`_tools`、`_timestamp`，但
该文件未加入冻结清单；其中 reasoning、输出上限、重试策略可改变而不触发该文件哈希校验。
配置、数据库连接、Investigation Repository、预算实现、MultiAgentRunner、依赖版本等执行依赖也未完整冻结。
`FrozenBudgetContract` 没有单次 `max_cost_usd`；Runner 用方案/总批次剩余额度作为 `RunBudget.max_cost_usd`，
导致两个方案的单次成本预算不同。预检没有将 Manifest 的重试、超时等参数逐项绑定到执行 Client。

最小修复验收：冻结实际调用依赖和环境版本；统一单次预算，单次上限与方案/总批次上限分离；修改任一执行
参数必须在 Client 创建前被拒绝。超时后服务端是否计费未知，需要披露不能保证远端取消或未知费用精确封顶。

### B5：证据角色评分会静默覆盖多次引用

`app/evaluation/holdout2_scoring.py::report_role_assignments` 用 Evidence ID 单键字典，将多个假设
对同一证据的 support / contradict 引用覆盖为最后一个角色。同一输出中的误用可能被正确引用掩盖。
推理竞争场景下，角色还可能依赖假设，不能将单个最终字典视为所有引用均正确。

最小修复验收：逐引用/逐假设记录角色；至少不能静默覆盖互相矛盾的角色；构造“先错误 support、后正确
contradict”的测试，确保错误保留并使角色门禁失败。语义相关性仍需单独复核。

## 需要披露但不阻断数据建设的限制

- 自动去重不能证明案例从未参与人工调试；独立身份依赖开发记录，不能把无重复等同于无泄漏。
- 没有真实独立复核者，匿名 Packet 不等于独立人工盲审。
- 因果短语门禁不是完整因果克制语义评分。
- 目前 Runner 没有 Case 子集或恢复跳过机制；此前建议的十二案例分批不能直接用现有 CLI 执行。
- 本轮仅复跑相关专项，不将旧的230项全量结果伪装为本轮全量执行结果。

## 初次检查验证（历史记录）

- `scripts/validate_holdout2_preflight.py`：通过，32 个冻结资产无漂移。
- `scripts/validate_holdout2_preflight.py --database`：通过，使用专属55432数据库；沙箱网络拒绝后获得权限重试。
- `ruff check .`：通过。
- H2套件/预检/Runner/Packet/Mock及No-Reviewer/HITL专项：25项通过。
- H2 PostgreSQL及真实进程恢复专项：6项通过。
- `git diff --check`：通过。
- 没有付费调用；没有 Git add/commit/push；唯一新增文件为本报告。

## 初次检查建议（已按上方修复后结论执行）

只修复 B1—B5 的评测正确性、记录和公平性缺陷，并增加针对这些边界的确定性回归；不要改案例、Prompt
或业务能力。通过后再重新冻结并等待明确付费授权。旧预检通过结论不能继续作为正式运行就绪证明。
