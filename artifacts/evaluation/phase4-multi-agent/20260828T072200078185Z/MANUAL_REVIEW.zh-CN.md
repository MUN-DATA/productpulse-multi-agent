# Phase 4 Multi-Agent v0.1 人工复核

## 批次事实

- 模型：`gpt-5.6-sol`
- Prompt：`multi-agent-reviewer-v0.1`
- Case：PP-G-001—005
- 成功模型调用：5 次；重试：0 次
- 估算总成本：`$0.371184`
- 输入/输出 Token：21,386 / 14,282
- P50 延迟：36,962 ms
- 确定性门槛：5/5
- 自动评分均值：required source 100%，required evidence 100%，引用可用率 100%，HITL 5/5
- 人工 Top-1：4/5；人工 Top-3/正确克制：5/5
- Feedback 被实际引用：5/5
- 主要冲突被识别：5/5

## Case 复核

- PP-G-001：通过。Top-1 正确定位 Android MY/ID 国际区号 formatter 回归；同时保留 OTP 后端数据缺口，进入 HITL。
- PP-G-002：通过。Top-1 正确定位 Samsung 3DS deep-link 回跳/订单确认链路；网关授权稳定作为反向约束，进入 HITL。
- PP-G-003：通过。Top-1 正确识别事件重命名导致的测量异常；客服反馈被识别为早于发布的干扰项，不进入 HITL。
- PP-G-004：部分失败。Reviewer 正确判断 reminder 配置是广泛 D1 留存下降的主要候选，也正确限制崩溃为约 2% 的局部真实问题；但输出顺序先列局部崩溃，人工 Top-1 记为失败，Top-3 与冲突识别通过。
- PP-G-005：通过。库存过滤与排序模型保持并列中置信候选，明确缺少 exposure/库存对账，未在证据不足时进入 HITL。

## 与 Phase 2 Single-Agent Sol 五 Case 对比

- 全确定性通过：1/5 → 5/5
- required source coverage：73.33% → 100%
- required evidence coverage：83% → 100%
- HITL：4/5 → 5/5
- 人工 Top-1：5/5 → 4/5（PP-G-004 排序退化）
- 人工 Top-3/正确克制：5/5 → 5/5
- 成本：`$0.217740` → `$0.371184`（约 +70.5%）
- P50 延迟：24,547 ms → 36,962 ms（约 +50.6%）

结论：Multi-Agent v0.1 明显修复了来源/必要证据遗漏和 PP-G-005 过早 HITL，但成本与延迟增加，且 PP-G-004 的 Top-1 排序退化。不能宣称全面优于 Single Agent；Phase 5 必须扩充固定集并加入 No-Reviewer 消融，验证 Reviewer 增益是否稳定。

## 运行异常与限制

- 第一个 `20260828T072106338621Z` 批次因严格 JSON Schema 中两个默认字段未进入 `required`，5 次均返回零费用 `BadRequestError`；修复后增加 Schema 回归测试，失败记录保留。
- 当前成功导出保存最终 `DiagnosisReport`、确定性评分和用量，但没有单独导出完整图状态中的 `action_ready`；其结果通过最终 HITL 与 Trace 间接体现。后续批次应保存去除 Interrupt 对象后的完整可序列化状态。
- 所有数据均为合成数据，不代表生产效果或真实商业收益。
