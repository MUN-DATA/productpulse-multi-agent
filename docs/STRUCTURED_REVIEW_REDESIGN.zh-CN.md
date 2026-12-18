# 结构化判断层：停止把所有职责压进三分类模型

2026-11-24。Implemented，确定性单元边界Verified；只读事件适配及合成数据库集成Verified；真实链路收益Planned。
本轮无训练或模型调用，不修改历史结果，不自动替换默认工作流。

## 已核实的问题

最新数据干预control旧开发21/21、新开发9/12；augmented旧开发20/21、新开发10/12。
剩余两条新开发错误是同一来源认证案例的两种句序：未根据认证信息选择有效来源。
旧开发新增错误是“退款查询为空，但账本中间窗口已清理”，模型误判refuted而非insufficient。
这些错误不能仅靠增加epoch保证修复：认证、规则适用性、窗口完整性都不应由分类器自由猜测。

## 新职责划分

1. Repository/Tool或明确人工输入提供可追踪事实、subject/predicate、scope/window、
   认证/适用/权威标记和采集完整性。未知必须保留None；不得由LLM生成这些信任标记。
2. 确定性结构化判断层处理可明确判定的状态和事件缺失。
3. 无适用结构化契约的语义内容继续走现有离线审阅提示；不能把insufficient自动升级成自由猜测。
4. 所有结果保留来源和条件，均不决定因果、HITL、写入或自动采纳。

新增`app/analytics/structured_review.py`：

- StateClaim/StateFact：显式声明目标对象、属性、互斥状态域；先过滤明确不适用/不认证/非权威来源，
  不确定信任或scope/window时返回insufficient，多权威冲突也返回insufficient。
  唯一适用状态与目标相同才supported；必须在明示互斥域内才可refuted。
- AbsenceClaim/LedgerFact：仅支持单个同范围账本；count>0反驳“没有发生”，
  count=0只有exhaustive=true且finalized=true才支持“没有发生”。清理、未知、未完成采集均不足。
- evidence_id和record_ids必须存在于提供的EvidenceEnvelope；完整窗口和scope严格匹配，
  不猜测范围包含关系，不擅自合并跨快照账本。
- 结构化决定保留used/excluded证据ID、原因码，requires_source_review=true、changes_approval=false。

例如查询返回0但exhaustive=false，判断永远为insufficient；不受自然语言句序影响。
若两个来源分别public/private，仅public来源经过认证，选择public；认证身份对调则结果反转。
这是明示关系的执行，不是从文本提取关系，也不是证明真实因果。

## 信任边界与未完成部分

函数目前是内部可选库，无公网API、数据库写入或模型接入。
调用者提供的标记本身不是加密验证；该模块不验证签名，也不能识别伪造输入。
只有来自工具/仓库或人工复核的标记才可作为条件。不得从Golden回填这些标记，
不得让模型先输出标签再反向生成字段，不能通过手工填正确条件宣称修复了模型。
来源认证/规则适用字段现有数据源尚未统一提供，因此自动适配仍Planned。

当前EvidenceEnvelope虽然有来源ID和窗口，但没有统一的签名校验、权威来源优先级、
完整采集水位；缺字段时只能明确“不具备此判断能力”，不能用摘要关键词偷偷代替。
实际接入应先选有真实字段的一个Repository/Tool路径，验证来源和快照后才扩大范围。
旧三分类模型保留用于非权威语义建议；本轮不降低其质量门槛来强行上线。

## 验证

12个新测试覆盖认证对调、规则适用/权威对调、未知信任、同等权威冲突、范围/时间错配、
来源记录不存在、严格布尔、完整性缺失、未最终采集、有事件反证、多账本拒绝隐式合并。
同时确认输入证据不被修改，决定不改变审批。

```sh
.venv/bin/pytest tests/test_structured_review.py tests/test_statement_review.py tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check app/analytics/structured_review.py tests/test_structured_review.py
git diff --check
```

本轮不是新质量评测，没有重新计算历史测试通过率。单元测试通过不能外推为自然语言理解或生产安全验证。
下一步最小任务是可信字段适配；若实际源没有所需字段，应停在人工辅助审阅，而非继续加训练碰运气。

理解检查：为什么结构化认证字段不能让LLM填写？为什么零记录不能自动推断未发生？
为什么代码判断通过不等于模型泛化问题已解决？


## 只读事件查询适配（2026-11-24）

新增 Repository → EventCountReceipt → EventAbsenceTool → review_absence 的可选链路：

- `app/repositories/event_absence.py`：使用现有只读角色与语句超时；单条参数化SQL同时读取调查Snapshot和事件计数，避免两次读取之间配置变化。仅支持明确的platform/app_version/region/os_version/user_group过滤；窗口为`[start,end)`，必须在调查观察窗口内。不存在的调查、非法范围不能伪装成零事件。
- `app/tools/event_absence.py`：保留查询标识、快照、窗口、过滤条件、计数与一个真实事件ID作为反证。核对回执与请求一致后才判断。零条始终insufficient；正数反驳事件缺失命题，但不证明真实业务因果。
- `scripts/review_event_absence.py`：可选只读命令行，输入AbsenceClaim JSON，输出包含请求和回执的JSON。结果文件排他创建，不覆盖第一次成功/失败；错误只记类型，避免连接信息泄漏。

当前数据库没有采集完整性/最终水位登记，所以exhaustive和finalized始终None。
authenticated仅表示数据来自受控数据库查询，不是外部事件真实性或签名认证。
query_id是查询定义的稳定哈希，不是数据内容不可变证明；查询时间单独记录。
查询引用不是原始事件，正数另保留witness_event_id，零数没有虚构事件ID。
EvidenceEnvelope.collected_at在本适配中表示查询时间，不代表原始采集时间。
状态类来源认证自动适配仍Planned；默认Agent工具注册表/API未启用此工具。

最小输入示例（PP-G-001既有开发Seed，不读取Golden）：

```json
{
  "kind": "absence",
  "subject": "investigation:pp-g-001",
  "event": "__productpulse_nonexistent_event_probe__",
  "scope": {"platform": "android"},
  "start": "2026-06-10T00:00:00Z",
  "end": "2026-06-17T00:00:00Z"
}
```

保存为claim.json后：

```sh
.venv/bin/python -m scripts.review_event_absence claim.json result.json
.venv/bin/pytest tests/test_event_absence_integration.py
```

验证记录：

- `.venv/bin/pytest tests/test_event_absence.py tests/test_structured_review.py tests/test_statement_review.py tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py`：129 passed。
- 新增13项离线测试覆盖零/正计数、回执错配、参数绑定、同语句Snapshot、非法范围、调查缺失、窗口越界；不是13条新质量案例。
- Ruff新增文件检查通过。
- PostgreSQL集成命令实际执行：1 failed，连接127.0.0.1:5432被拒绝，尚未执行SQL断言。没有启动共享服务或修改任何数据库。不能称数据库验证通过。
- 无训练、模型推理、付费API、Git写操作；未改历史训练/评测资产。

下一步先恢复ProductPulse数据库的可用连接，执行已准备的只读集成测试，之后再考虑真实业务观察陈述的可选调用。此适配不代表LoRA泛化问题已解决。


## 数据库连接恢复与复验（2026-11-24）

上一轮连接拒绝的记录保留。原因是本机Postgres.app 18实例停止，日志显示此前正常关闭。
本轮使用既有数据目录、5432端口及原auth_permission_dialog认证参数启动实例；
未修改配置、重建数据库、重跑Seed或连接其他业务数据库。当前服务保持运行。

实际执行：

```sh
.venv/bin/pytest tests/test_event_absence_integration.py tests/test_event_absence.py tests/test_structured_review.py
.venv/bin/python -m scripts.review_event_absence artifacts/structured-review/20261124/absence-claim.json artifacts/structured-review/20261124/absence-result.json
```

结果：26 passed（其中1项真实数据库集成，25项单元测试）；CLI完成，count=0、decision=insufficient。
集成测试使用既有PP-G-001合成事件，确认正计数及原始witness ID、空查询不足、越界窗口拒绝。
回执位于`artifacts/structured-review/20261124/absence-result.json`，包含快照、查询时间与条件；model_calls=0。
这是查询与判断契约验证，不是新的独立质量评估，也不能推断真实业务收益或LoRA质量改善。

来源认证/权威字段自动适配及真实业务收益验证仍Planned。下一步需先确定可信来源登记与
身份校验依据；数据库可连接不等于其中每条外部来源都已认证，不能直接补true标记。

## 来源身份与权威字段核查（2026-11-24）

核查已完成；来源认证自动适配仍Planned。证据文件：
`artifacts/structured-review/20261124/source-field-audit.json`。
只读连接实际为productpulse_dev/productpulse_runtime_reader，transaction_read_only=on；
核查该角色可见runtime的200列，同时检查迁移、Change/Feedback Repository与Tool实现。
未读取Golden、PP-H2案例或外部业务数据库。
PP-G-001实际记录为81,970条事件、5条反馈、2条变更，均标记合成；这些数量不是认证正确率。

### 已有字段能证明什么

- event_id/feedback_id/change_id、source_record_ids：数据库记录定位及引用关联，不证明提交者身份。
- data_snapshot_version：数据版本标签，不是内容签名或不可变快照证明。
- observed_at/effective_at/collected_at及scope：记录所声称的时间和范围，不证明真实来源、完整采集或因果。
- requester_key：请求者关联键，无身份验证机制与校验记录，不能推导authenticated=true。
- change_type/module/exposure_rule：变更分类和适用描述，无来源优先级/权威授权语义。
- provenance.tool/query/version：工具生成路径，可辅助追踪；EvidenceEnvelope.provenance是普通字典，不能仅凭其中写着verified/authenticated就授权。
- is_synthetic：合成数据标识，不是来源认证。
- 数据库只读角色：约束访问与写入能力，不为每条外部记录背书。

### 当前缺失的验证依据

未发现外部来源身份注册/绑定、校验方式及校验结果记录、有效期/撤销状态，
也没有按subject/predicate/scope限定的权威授权、优先级和冲突裁决规则。
不存在可据此自动填充StateFact.authenticated或authoritative=true的现成映射。
普通JSON列可容纳任意文本，但没有对应验证代码和契约，不能据此宣称已有认证能力。
未来适配至少需要可追踪的校验回执（来源标识、绑定依据、校验方式/时间/结果），以及
明确作用域和有效期的权威规则。人工复核也必须记录复核者与依据；不以手写true替代。
当前不新增空注册表，不回填Seed/Golden，不把反馈请求者或release记录默认设为权威。

### 落地边界与验证

事件工具现在明确输出：attestation_scope=stored_database_records_only、
external_source_authenticated=null、source_authoritative=null。
LedgerFact.authenticated=true仅证明受控SQL统计的数据库记录，不能复用为StateFact来源认证。
现有结构化状态判断的信任标记仍属于内部调用者责任，不是对任意调用者的安全认证接口。
新增2项测试在摘要/provenance伪称已认证/权威时，确认未知身份或权威仍返回insufficient；
事件工具测试确认来源认证字段保持null。默认Agent工作流不变。

```sh
.venv/bin/python -m pytest tests/test_event_absence_integration.py tests/test_event_absence.py tests/test_structured_review.py tests/test_statement_review.py
```

结果38 passed（包含真实PostgreSQL只读集成），Ruff与git diff --check通过。
首次直接调用pytest子集出现2项experiments模块导入失败（35 passed），改用python -m pytest
保证仓库根目录在导入路径后通过；未删除失败，也未通过修改业务逻辑掩盖环境问题。
本轮无模型调用、训练或付费。此结论是来源能力边界核查，不是实际业务收益验证。

## 来源校验回执契约（2026-11-24）

新增`app/analytics/source_attestation.py`，内部可选契约与预检查Implemented，单元边界Verified。
它解决“回执属于哪条记录、能否进入后续验证”的问题，不执行外部身份认证。

输入为受控Repository提供的期望绑定SourceBinding、待检SourceReceipt、当前时间和可选授权范围。
SourceBinding包含source_id、record_id、snapshot、payload_sha256；期望绑定不得直接复制待检回执。
SourceReceipt包含版本、回执ID、绑定、verifier_id、method、proof_ref、reported_outcome、
checked_at/valid_until。授权单独使用AuthorityScope，包含policy_ref、subject、predicate和scope。
身份验证成功也不自动意味着该来源有权决定此属性。有效期采用[checked_at,valid_until)。

输出ReceiptPreflight保留回执ID、原因、是否具备送验条件；authenticated与authoritative的类型
限定为None，changes_approval限定为false。eligible_for_verification不是认证通过或可采纳。
未提供回执、绑定错配、时间失效、未报告成功、授权范围错配均阻止送验。
即使所有格式检查通过，仍报告trusted_verifier_and_revocation_check_unavailable。
proof_ref仅是引用，不自动打开URL或执行其中内容；reported_outcome是未验证声明。

最小例子：来源A/记录1的回执不能用于来源B或记录2；内容hash发生变化也不能复用。
即使回执写着signature/verified，没有受信任验证器、密钥/连接器身份绑定和撤销检查，也不会设true。
人工复核method同样需要经过认证的复核者与独立复核记录，不能凭字符串名字信任。

本轮14项新测试覆盖三种自称校验方式、不同时效/绑定、缺失/失败回执、身份与授权分离，
以及严格字段契约；与结构化判断、事件适配和语义提示回归共51 passed：

```sh
.venv/bin/python -m pytest tests/test_source_attestation.py tests/test_structured_review.py tests/test_event_absence.py tests/test_statement_review.py
.venv/bin/ruff check app/analytics/source_attestation.py tests/test_source_attestation.py
git diff --check
```

没有增加数据库表、迁移、认证服务或默认Agent路径，没有模型/网络调用。此次为纯契约变更，
数据库SQL未变，未重复运行上一轮已通过的数据库集成。
真实来源选择、规范化payload与hash生成、受信任验证器、回执持久化与撤销查询均Planned。
在确定实际来源前，不继续搭建空认证基础设施。该模块不取代已有内部StateFact调用者的责任，
也不宣称形成安全隔离；更不能使用手工回执重算历史微调成绩。

下一步最小任务：选择一个有真实身份校验依据的来源，再定义其绑定与验证流程。
若仅使用现有合成Seed，则只能验证模拟流程，必须单独报告，不能称真实认证或业务收益。
面试表达：将来源身份、授权范围与回执预检查拆开，防止把可追溯元数据误当认证结论；
当前完成契约与失败边界测试，未接入真实认证服务。

## 从真实数据库独立生成绑定（2026-11-24）

选择现有PostgreSQL作为可核验的本地记录来源，新增
`app/repositories/source_binding.py`，不把它包装成外部发布者身份验证。
支持三个固定来源：productpulse:runtime:product_events、feedback_items、change_records。
SOURCES白名单固定表名/主键；调查与记录ID参数化，单SQL将记录与调查Snapshot关联。
连接仅使用productpulse_runtime_reader，并核对实际角色与只读事务；不允许Evaluator作为数据源。

observe从实际行的`to_jsonb(r)::text`生成UTF-8 SHA-256，返回SourceBinding及查询时间、角色，
不返回原始正文。规范版本postgres-jsonb-text-utf8-v1；UTC由连接设置保证。
它是当前PostgreSQL表示的完整行哈希，不是跨数据库/跨主版本的通用JSON规范签名。
字段新增、原始正文/元数据变化均会改变绑定，应重新生成；本轮未定义兼容迁移。
check_receipt每次重新读取期望绑定，再调用既有预检查；不复制候选回执的hash作为期望值。
不存在或跨Snapshot记录抛出LookupError，不能伪装成成功；无回执返回missing_receipt。

观察与使用之间仍可能发生数据变化，结果只是observed_at时刻的绑定观察，不是不可变快照证明。
查询角色与只读权限只约束访问；本地数据库管理员仍可修改数据，本实现不提供防篡改存储或数字签名。
外部身份与权威字段固定未知，不接入StateFact的true标记、不改变审批和默认Agent路径。

验证命令：

```sh
.venv/bin/python -m pytest tests/test_source_binding*.py tests/test_source_attestation.py tests/test_event_absence*.py tests/test_structured_review.py tests/test_statement_review.py
.venv/bin/ruff check app/repositories/source_binding.py tests/test_source_binding*.py
git diff --check
```

61 passed，包含3项新增真实PostgreSQL集成（每个来源一项）和既有事件集成；
新增6项单测验证正文hash、无正文输出、固定来源白名单、参数化、缺失记录及角色/只读边界。
集成使用PP-G-001合成开发数据与明确标为测试的自报回执：匹配仍保留未知认证，
全零伪造hash被拒，PP-G-003调查不能复用PP-G-001记录。没有修改原始数据来制造通过结果。
真实无回执示例保存`artifacts/structured-review/20261124/live-source-binding.json`：
change:flag:001查询成功，missing_receipt，authenticated/authoritative=null，model_calls=0。

当前完成的可用增量是：回执绑定可以与实际数据库独立核对，而不只是校验字段格式。
真实外部身份验证、权威规则和真实业务收益仍Planned；当前没有这类真实凭据，不能自动完成。
下一步如要验证外部身份，需选定实际连接器/签名来源及其可信身份配置；
若继续合成演示，必须明确标记模拟，不继续无依据增加认证基础设施。
