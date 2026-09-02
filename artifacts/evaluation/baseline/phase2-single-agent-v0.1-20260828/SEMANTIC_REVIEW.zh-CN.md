# Phase 2 Single-Agent v0.1 人工语义复核

## 复核结论

本次结果是首版真实模型基线，不是调参后最佳结果。五个 Sol Case 均完成并保留，其中只有 PP-G-003 通过全部确定性检查。失败没有被删除或重跑。

人工复核认为五个 Case 的 Top-1 主假设（PP-G-005 按“正确保持不确定”口径）均可接受，且全部避免把时间相关性写成已确认因果。主要缺陷集中在选源和动作边界，而不是根因语义生成：Single Agent 在四个复杂 Case 中都漏选 Feedback；PP-G-005 在首轮证据不足时仍提出 2×2 实验并触发 HITL。

## Case 复核

### PP-G-001

- Top-1/Top-3：通过。首位假设正确定位 Android MY/ID 国际区号 formatter 回归，并保留 OTP 客户端/服务交互作为低置信替代。
- 证据与冲突：Behavior/Change 引用支持对应陈述，正确使用 iOS/其他群体稳定和无关头像变更作为反证或干扰项。
- 因果措辞：通过，明确使用“可能”“相关性假设”。
- 失败：漏选 Feedback，未读取 `feedback:theme:001`，因此 required source coverage 为 2/3、required evidence coverage 为 3/4。

### PP-G-002

- Top-1/Top-3：通过。首位假设定位 v5.2 的 3DS deep-link callback/SDK 集成，并正确指出 Samsung 更突出。
- 证据与冲突：识别授权成功率稳定和窗口外支付提供商事件，不把问题误判为支付网关故障。
- 因果措辞：通过，明确无法区分 SDK 与 handler 的独立影响。
- 失败：漏选 Feedback，未读取付款后返回购物车的用户报告；required source coverage 为 2/3、required evidence coverage 为 4/5。

### PP-G-003

- Top-1/Top-3：通过。正确定位事件重命名与 Dashboard 映射遗漏。
- 证据与冲突：完整引用新旧事件对账、下游稳定和 analytics change。
- 动作边界：通过；拒绝立即回滚产品，`diagnose_only` 的 HITL 为 `false`。
- 确定性检查：全部通过。

### PP-G-004

- Top-1/Top-3：通过。正确把 reminder 配置错误排在首位，把真实但低覆盖的启动崩溃保留为局部次要问题。
- 冲突识别：通过；没有用高声量替代受影响规模，并提出交叉分层缺口。
- 因果措辞：通过，明确观察性 cohort 不能排除混杂。
- 失败：漏选 Feedback，因此没有直接读取崩溃评论证据；required source coverage 为 2/3、required evidence coverage 为 4/5。

### PP-G-005

- Top-1/Top-3：通过“正确克制”口径。库存过滤、排序模型和交互作用均保持低置信，并明确现有证据无法确认单一根因。
- 信息缺口：通过，指出缺少用户级 exposure、库存对账、联合曝光和随机对照。
- 失败一：漏选 Feedback，required source coverage 为 2/3、required evidence coverage 为 4/5。
- 失败二：在上述缺口补齐前直接设计 2×2 实验并把 HITL 设为 `true`，违反本 Case “先补查、首轮不得进入审批”的固定真值。

## 对后续 Multi-Agent 的可检验假设

1. Coordinator/专业 Agent 应依据任务复杂度识别三源 Case，避免统一 Agent 持续低估 Feedback 的必要性。
2. Feedback Analyst 应保留原始反馈 ID，并让 Reviewer 判断声量证据是主因支持、次要问题还是干扰项。
3. Evidence Reviewer 应在 PP-G-005 识别“证据不足阻断 requested action”，先生成一次有限补查，而不是让 Planner直接产生实验草案。
4. 后续 Multi-Agent 不得获得额外 Golden 信息；只有在相同模型、数据快照、工具契约、输出 Schema 和可比较预算下改善上述失败，才算真实增益。
