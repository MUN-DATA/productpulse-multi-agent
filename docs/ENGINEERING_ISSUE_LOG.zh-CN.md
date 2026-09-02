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
- 当前状态：`Verified（离线与集成测试范围）`；尚未执行 v0.2 真实模型复验，不能宣称 PP-G-004
  真实 Top-1 已修复。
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
- 当前状态：`Verified`；Phase 5 全量 `94 passed`，新导出缺少显式 `approach` 时会在构造期失败。

## 记录规则

以后发现以下问题时必须在当轮主动告知用户，并追加本文件：

- 真实运行与自动测试结果不一致；
- 自动评分通过但人工语义复核失败；
- 成本、延迟、路由、HITL 或副作用明显退化；
- 需要改变已冻结的 Prompt、Schema、规则或数据版本；
- 修复可能过拟合单个 Golden Case；
- 工程故障影响真实评估的有效性。
