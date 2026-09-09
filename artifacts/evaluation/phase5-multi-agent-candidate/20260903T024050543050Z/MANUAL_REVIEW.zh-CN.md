# Phase 5 Reviewer v0.2 Candidate 人工复核

## 批次结论

- Candidate 门禁：`Failed`，不得冻结为正式 Phase 5 Multi-Agent 候选。
- 模型：`gpt-5.6-sol`，reasoning effort `low`。
- Prompt：`multi-agent-reviewer-v0.2`。
- 总估算成本：`$0.277676`，低于授权上限 `$1.00`。
- 完成并可评分：4/5；PP-G-002 在本地语义契约校验时失败。
- 全部五 Case 确定性通过：3/5。
- 已完成 Case 中，人工 Top-1/正确克制：4/4；HITL：4/4。

不能把 4/4 表述为五 Case 质量 100%，因为 PP-G-002 没有形成可复核的最终报告。

## Case 复核

### PP-G-001：通过

Top-1 正确指向 Android MY/ID 国际区号 formatter 回归，保留 OTP 延迟与无关头像变更作为替代/
不太可能解释；必要来源、证据、引用和 HITL 均通过。因果措辞保持为 associated/pending validation。

### PP-G-002：失败

API 返回了可计费结构化文本，但其中至少一个 medium/high hypothesis 没有 supporting evidence，违反
`ReviewDraft` 的证据义务，Pydantic `ValidationError` 阻止报告进入 Planner。本批次旧实现没有保存原始
无效输出，也没有把该次调用 Token/成本写入 Run Trace；会话级 Guard 已计入费用。

由总成本减去四个成功 Case 可推得该调用估算成本约 `$0.053592`，但 Token 明细无法从本地 artifact
恢复，因此只作为推算值，不冒充完整 Trace。

### PP-G-003：通过

Top-1 正确识别旧/新 onboarding 事件名不兼容造成的测量异常；真实产品退化仅作为低排序替代解释，
并正确保持 `diagnose_only`、HITL=false。

### PP-G-004：目标修复成功

Top-1 已变为 reminder 默认关闭配置，直接解释主要 D1 留存指标和广泛新用户群体；旧设备启动崩溃
被保留为第二位局部贡献问题。说明 v0.2 的 relationship、scope/metric alignment 与确定性 ranker
在本次真实 Case 中达到了预期。

### PP-G-005：语义克制正确，确定性失败

系统并列保留库存过滤与排序模型两个中置信候选，明确缺少 exposure/库存对账，正确不进入 HITL。
但没有引用 `behavior:segment:005`，必要证据覆盖率为 0.8，因此确定性门槛失败。

## 决策与下一步

v0.2 证明了 PP-G-004 排序设计方向有效，但整体 Candidate 仍因 PP-G-002 工程失败和 PP-G-005
证据覆盖退化而不通过。下一版本必须先补齐失败响应可观测性，再用通用证据义务设计减少无支持的
medium/high 假设与遗漏必要群体证据；不得添加 PP-G-002/005 专属关键词或直接读取 Golden。

任何修复后真实重跑必须使用新 Prompt/运行版本并重新取得用户付费授权。
