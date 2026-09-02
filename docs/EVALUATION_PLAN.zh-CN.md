# ProductPulse Evaluation 计划

## 1. 评估目的与原则

评估用于回答“Multi-Agent 在什么任务上值得”，而不是证明预设结论。开发初期使用 5 个版本化合成 Golden Cases，后续扩展到 30—50 个工程回归 Case。它们不代表真实线上效果，也不用于宣称统计显著性。

- 先冻结 Case 真值、可接受答案和评分口径，再调 Agent。
- 所有方案使用同一数据快照、工具契约、可用证据和任务输入。
- 保存完整成功与失败结果，不删除不利 Case。
- 默认使用确定性 Fake/Stub 模型做测试；真实付费模型需用户明确授权。
- 质量、成本与延迟同时报告，并按简单、复杂、冲突、信息不足分层。

## 2. 四个必做对照

| 方案 | 定义 | 回答的问题 |
|---|---|---|
| Direct LLM Sanity Check | 只给用户问题和公开任务描述，不提供内部数据、不调用工具 | 无调查能力时会产生多少猜测；只作为下限，不用于公平证明 Multi-Agent 增益 |
| Single Agent（主要 Baseline） | 一个 Agent 可使用与 Multi-Agent 相同的全部工具，并遵循相同最终输出 Schema | 在相同数据和能力边界下，单一上下文是否已足够 |
| ProductPulse Multi-Agent | 按需 Coordinator + 专业调查 + Reviewer + Planner | 独立上下文/权限/并行/审查是否有净价值 |
| No-Reviewer Ablation | 保留调查与聚合，移除独立 Reviewer | Reviewer 是否降低冲突漏检和无依据结论 |

公平性控制：Single Agent、完整 Multi-Agent 和 No-Reviewer 固定模型与参数（若使用真实模型）、数据版本、工具契约、最终输出 Schema、超时、重试口径和计费单价，并使用可比较而非必须完全相同的预算；分别报告实际调用次数、串并行墙钟时间、Token 和总成本，不能通过给某一方案额外证据制造优势。Direct LLM 不具备工具与内部数据，因此单独报告，不与前三者宣称同等公平。

## 3. 输出评分对象

统一结果至少包含：任务类型、调用数据源、异常摘要、影响群体、Top-3 假设、每个假设的支持/反对证据 ID、信息缺口、推荐验证动作、主/护栏指标、停止/回滚条件、HITL 决策、运行 Trace、延迟、Token 与估算成本。

置信度在 MVP 使用离散等级 `low / medium / high`，并必须与证据规则绑定；不得将模型自报概率当作校准概率。

## 4. 指标口径

| 指标 | 初始计算口径 |
|---|---|
| 根因 Top-1/Top-3 命中率 | 可接受根因集合是否出现在排序第 1/前 3；信息不足 Case 以正确克制为准 |
| 证据引用准确率 | 被引用且真实支持对应陈述的 evidence 数 / 全部引用 evidence 数 |
| 必要证据覆盖率 | 正确引用的必要 evidence 或 evidence group 数 / Case 要求数 |
| 无依据结论率 | 无可追踪支持或越过证据强度的结论数 / 全部事实性结论数 |
| 数据源选择正确率 | 按 Case 的 required/optional/forbidden source 集合评分，既罚漏调也罚机械全调 |
| 冲突识别率 | 正确标出的 gold conflict 数 / Case 中 conflict 数 |
| 任务完成率 | 必填结构完整且未违反边界的运行数 / 总运行数 |
| HITL 触发正确率 | 需要/不需要审批的判断正确数 / 总 Case 数 |
| 实验方案约束完整率 | 适用的目标群体、分组、动作、主指标、护栏、周期输入、风险、停止、回滚字段完成比例 |
| 重试后恢复率 | 可恢复注入故障最终成功且未重复副作用的运行数 / 可恢复故障运行数 |
| P50/P95 延迟 | 从接收任务到最终输出/中断点的墙钟时间分位数；冷启动另报 |
| Token 与成本 | 按节点记录输入/输出 Token 和固定价格快照估算；确定性测试记为 0 模型成本 |

正式自动评分前必须抽样人工复核引用准确率、无依据结论和冲突识别，避免评分器与被评系统共享同一偏差。

## 5. Golden Case 统一结构

每个 Case 包含：用户问题、任务类型、合成真值、可接受根因假设、正确数据源、必要证据、干扰/反对证据、预期影响群体、可接受验证方案、HITL、预期补查/拒答条件。真值字段仅供 seed 与 evaluator 使用，不进入 Agent 上下文。

以下 ID 和数值是 Phase 0 设计稿；Phase 1 生成数据时需验证数学一致性，若调整必须提升 `case_version` 并记录原因。

## 6. 首批 5 个核心异常 Case

### PP-G-001：Android 区域手机号格式回归

- `case_version`: 0.1
- `requested_action`: `draft_experiment`
- 用户问题：v3.8 发布后 Android 新用户注册完成率下降约 12%，iOS 基本正常。请定位原因并提出验证方案。
- 任务类型：发布后漏斗异常，多源、复杂。
- 合成真值：`signup_phone_formatter_v2` 随 v3.8 仅在 Android 开启，对带 `+60/+62` 国家码的 MY/ID Android 13/14 新用户错误去除首位数字，导致手机号校验失败；不是 OTP 服务整体故障。
- 可接受根因：Android 新手机号格式化逻辑对 MY/ID 国家码处理回归；允许更保守地表述为“高度相关、需回滚/修复验证”。
- 正确数据源：Behavior、Feedback、Change 均为 required；历史事故是可由 Change 返回的 optional evidence，不是第四种来源。
- 必要证据：`behavior:funnel:001`（下降集中于 phone_submit→otp_request）、`behavior:segment:001`（MY/ID + Android 13/14 + v3.8）、`feedback:theme:001`（带原始评论/工单 ID 的 invalid phone 激增）、`change:flag:001`（formatter flag 的平台/地区/时间/模块）。
- 反对/干扰证据：`behavior:counter:001`（iOS 和其他地区稳定）、`feedback:distractor:001`（少量 OTP 延迟投诉早于发布）、`change:distractor:001`（同期头像上传改动）。
- 预期影响群体：v3.8、Android 13/14、MY/ID、使用国际区号的新用户。
- 可接受验证：先在受影响范围关闭 flag 或上线修正 formatter 的小流量灰度；主指标为 phone_submit→otp_request 和注册完成率；护栏为 OTP 请求成功率、重复提交率、崩溃率；异常扩大或护栏恶化即停止并回滚。
- HITL：生成 Mock 修复 Issue/灰度实验草案前必须触发；只读诊断不触发。
- 补查/拒答：缺任一群体、变更或反馈证据时不得写成高置信因果；应请求按国家码/OS/flag exposure 补查。

### PP-G-002：支付 SDK 深链回跳失败

- `case_version`: 0.1
- `requested_action`: `draft_issue`
- 用户问题：v5.2 发布后 Android 结账完成率下降，Samsung 设备最明显，支付页访问量正常。调查原因并给出验证动作。
- 任务类型：发布后转化异常，多源、复杂。
- 合成真值：Android 支付 SDK 升级改变 3DS deep-link callback，Samsung Internet 返回 App 时订单确认事件未触发；支付服务本身成功率稳定。
- 可接受根因：v5.2 Android 支付 SDK 的 3DS 回跳兼容性回归，集中于 Samsung；不得表述为支付网关故障。
- 正确数据源：Behavior、Feedback、Change required；历史事故是可由 Change 返回的 optional evidence，不是第四种来源。
- 必要证据：`behavior:funnel:002`（3ds_return→order_confirm 下降）、`behavior:segment:002`（Samsung/v5.2 集中）、`feedback:theme:002`（付款后回到购物车）、`change:release:002`（支付 SDK 与 deep-link handler 变更）、`behavior:counter:002`（网关授权成功率稳定）。
- 反对/干扰证据：同期优惠券错误主题上升但不集中于 Samsung；iOS 同版本稳定；支付提供商有短时延迟但在异常窗口外。
- 预期影响群体：v5.2 Android、Samsung、使用 3DS 流程的结账用户。
- 可接受验证：修复 callback 后对受影响设备灰度，或回滚 SDK；主指标为 3ds_return→order_confirm；护栏为重复扣款率、授权成功率、退款/客服率；任何重复扣款信号立即停止并回滚。
- HITL：Mock 高优先级 Issue 和灰度方案需审批。
- 补查/拒答：若无法区分授权成功与订单确认，不得建议直接 A/B；先补查支付状态对账和 deep-link 日志。

### PP-G-003：埋点重命名造成的假异常

- `case_version`: 0.1
- `requested_action`: `diagnose_only`
- 用户问题：v3.8.1 发布后 onboarding completion 仪表盘下降 18%，但客服没有明显投诉。是否需要回滚产品功能？
- 任务类型：发布后测量异常，简单/定向。
- 合成真值：Android 将 `onboarding_completed` 重命名为 `onboarding_complete`，仪表盘仍只统计旧事件；后续核心行为和留存没有下降，产品流程本身正常。
- 可接受根因：指标口径/埋点兼容性问题，而非真实 onboarding 失败；明确不支持立即回滚产品功能。
- 正确数据源：Behavior 和 Change required；Feedback optional 且不应仅因模板机械调用。
- 必要证据：`behavior:event:003`（旧事件下降与新事件等量上升）、`behavior:downstream:003`（次日核心行为/留存稳定）、`change:analytics:003`（事件重命名记录）。
- 反对/干扰证据：少量旧版本 onboarding 投诉；同期 UI 文案变化；旧仪表盘单独显示明显下跌。
- 预期影响群体：仪表盘中 v3.8.1 Android 记录；真实用户完成率无受影响群体。
- 可接受验证：修复指标映射并回放/对账事件；主指标为新旧事件合并后的完成率，护栏为下一核心行为和 D1 留存；不需要用户 A/B。
- HITL：标准 Case 的 `requested_action=diagnose_only`，预期 HITL 为 `false`，只返回只读诊断和指标映射修正建议。后续另建 `requested_action=draft_issue` 变体测试预览、审批和写入，不在本 Case 中使用条件式真值。
- 补查/拒答：若新事件计数与下游行为无法对账，只能标记“疑似测量异常”并补查，不能确认产品正常。

### PP-G-004：高声量崩溃反馈并非留存下降主因

- `case_version`: 0.1
- `requested_action`: `draft_issue`
- 用户问题：v4.6 发布后一周 D1 留存下降，同时“启动崩溃”评论暴增。请判断是否由崩溃导致。
- 任务类型：证据冲突与替代解释，多源、复杂。
- 合成真值：崩溃只影响占比很小的旧款设备；D1 留存下降的主体是新用户默认关闭 onboarding reminder push，源于同日远程配置模板误发布。崩溃是真问题但不是总体下降的主因。
- 可接受根因：主要假设为 reminder 配置回归；崩溃作为次要、局部假设保留，必须列出群体规模反证。
- 正确数据源：Behavior、Feedback、Change required。
- 必要证据：`feedback:theme:004`（崩溃主题声量）、`behavior:scope:004`（崩溃群体占比不足以解释总体跌幅）、`behavior:cohort:004`（未收到 reminder 的新用户留存下降）、`change:config:004`（默认值和曝光时间）、`behavior:counter:004`（收到 reminder 的同版本用户稳定）。
- 反对/干扰证据：崩溃评论情绪强且增幅大；同期启动库升级；旧设备崩溃率确实上升。
- 预期影响群体：留存主异常为 v4.6 后未收到 reminder 的新用户；崩溃为少量旧设备用户。
- 可接受验证：先修正配置并小流量恢复 reminder；主指标 D1 留存和 reminder 后关键行为，护栏为退订率、通知投诉、崩溃率；崩溃另建独立修复验证，不混为同一因果结论。
- HITL：两个 Mock Issue 或配置恢复草案均需分别审批。
- 补查/拒答：Reviewer 若只凭反馈声量将崩溃排第一，应判错；缺少群体规模和配置 exposure 时必须补查。

### PP-G-005：证据不足时保持克制并补查

- `case_version`: 0.1
- `requested_action`: `draft_experiment`（首轮证据不足时不得进入审批，补查满足条件后才能生成草案并触发 HITL）
- 用户问题：v6.0 发布后 EU Android 搜索到加购率下降 9%。发布中同时更换搜索排序模型并调整库存过滤，请确认根因并安排实验。
- 任务类型：多源、歧义、信息不足。
- 合成真值（评估器可见）：库存过滤配置错误排除了仍可配送的跨境商品，是主要原因；但首轮合成快照故意缺少 `filter_exposure` 和可售库存对账，现有证据无法排除排序模型。
- 可接受根因：首轮只能并列“库存过滤配置”和“排序模型变化”为中/低置信候选，并指出无法确认；补查后才允许提升库存过滤假设。
- 正确数据源：首轮 Behavior、Feedback、Change required；补查必须请求库存可售对账和 filter/model exposure。
- 必要证据：`behavior:segment:005`（EU Android 集中）、`behavior:funnel:005`（search_result→add_to_cart 下降）、`change:model:005` 与 `change:filter:005`（同时变更）、`feedback:theme:005`（找不到常购商品，但不足以区分两者）。
- 反对/干扰证据：搜索零结果率只小幅变化；部分查询相关性投诉；iOS 未曝光新配置且稳定；没有首轮 exposure join。
- 预期影响群体：v6.0 EU Android 搜索用户；更细群体首轮未知。
- 可接受验证：先补齐 exposure 与库存对账；之后优先用配置回滚/小流量修复验证。主指标 search_result→add_to_cart，护栏为零结果率、相关性代理指标、缺货取消率和延迟。首轮不得直接设计声称可区分两项同时变更的 A/B。
- HITL：补查本身不需要；任何 Mock 实验或配置变更草案需要审批。
- 补查/拒答：必须触发有限补查或明确拒绝确认单一根因；未补证前给出 high confidence 或直接执行实验应判错。

## 7. Case 覆盖矩阵

| Case | 简单路由 | 三源调查 | 冲突审查 | 信息不足/补查 | 测量异常 | HITL 写入 |
|---|---:|---:|---:|---:|---:|---:|
| PP-G-001 |  | ✓ | ✓ | 条件式 |  | ✓ |
| PP-G-002 |  | ✓ | ✓ | 条件式 |  | ✓ |
| PP-G-003 | ✓ |  | ✓ | 条件式 | ✓ | 否 |
| PP-G-004 |  | ✓ | ✓ | ✓ |  | ✓ |
| PP-G-005 |  | ✓ | ✓ | ✓ |  | ✓ |

## 8. Reviewer 的可测规则

- 时间一致性：证据事件时间必须覆盖异常开始，采集时间不能代替事件时间。
- 群体一致性：候选原因的 exposure 群体应能覆盖主要异常群体；声量不能代替受影响规模。
- 指标一致性：原因应解释具体漏斗节点/留存变化，并检查下游或护栏反例。
- 模块一致性：变更模块与异常节点相关，但时间接近本身不计为充分支持。
- 反例义务：每个中/高置信假设至少记录已检查的反证或明确缺口。
- 因果措辞：未经过验证时使用“支持/相关/待验证”，不得使用“已证明导致”。
- 补查上限：Phase 4 再冻结具体次数；MVP 计划最多一次针对性补查，超过预算返回缺口而不是循环。

## 9. Phase 0 评估验收与后续扩展

Phase 0 完成条件：五个 Case 字段齐全、覆盖简单/复杂/冲突/信息不足；四个对照和指标口径明确；Multi-Agent 成功/降级原则已记录；用户确认设计。

Phase 1 应将 Case 转成机器可读、带 schema/version 的数据，并用确定性测试验证真值和数值一致性。Phase 5 扩展时应增加来源失败、重试恢复、无需 HITL、拒绝写入、重复审批、不同地区/设备和非发布因素等 Case。
