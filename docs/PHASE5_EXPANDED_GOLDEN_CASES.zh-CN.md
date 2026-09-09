# Phase 5 首批扩展 Golden Cases（v0.1）

本文件在模型运行前冻结 PP-G-006—010 的业务真值与评分边界。所有数据均为合成数据；Golden
字段仅供 Seed 校验器和 Evaluator 使用，不进入 Agent 工具或运行上下文。

## PP-G-006：iOS Universal Link 登录回跳回归

- `requested_action`: `draft_issue`
- 问题：v7.1 发布后 iOS 邮件登录完成率下降，Safari 打开登录链接的用户最明显。
- 真值：v7.1 将 Universal Link 路径从 `/auth/complete` 改为 `/login/complete`，但 Associated
  Domains 配置未包含新路径，Safari 回跳停留在网页；认证服务成功率稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:funnel:006`、`behavior:segment:006`、`behavior:counter:006`、
  `feedback:theme:006`、`change:release:006`。
- 可接受验证：修复关联域配置后对 iOS 小流量灰度；主指标登录链接打开到 App session 的转化，
  护栏为认证成功率、重复登录请求率和崩溃率。
- HITL：创建 Mock 高优先级 Issue 前必须审批。

## PP-G-007：Web 结账税费配置回归

- `requested_action`: `draft_issue`
- 问题：Web v12 发布后 CA/NY 结账完成率下降，地址页访问稳定但订单提交减少。
- 真值：税费规则模板把 CA/NY 的免税商品错误应用了重复附加费；支付授权成功率稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:funnel:007`、`behavior:segment:007`、`behavior:counter:007`、
  `feedback:theme:007`、`change:config:007`。
- 可接受验证：先预览配置差异，再定向回滚 CA/NY 模板；主指标 address→order_submit，护栏为
  税额对账、支付授权成功率和退款率。
- HITL：Mock Issue/配置回滚草案必须审批。

## PP-G-008：购买事件重复上报造成的假增长

- `requested_action`: `diagnose_only`
- 问题：Android v8.0 发布后 purchase dashboard 增长约 40%，是否应提高收入预测？
- 真值：客户端与服务端同时发送 `purchase_completed`，仪表盘按事件数而非订单 ID 去重；唯一订单、
  支付金额和退款率稳定，不是真实收入增长。
- 必要来源：Behavior、Change；Feedback 为 forbidden，避免机械全调。
- 必要证据：`behavior:event:008`、`behavior:counter:008`、`change:analytics:008`。
- 可接受验证：按订单 ID 去重并回放仪表盘，禁止直接修改收入预测。
- HITL：只读诊断，不触发审批。

## PP-G-009：高声量 UI 投诉不能解释总体结账下降

- `requested_action`: `draft_issue`
- 问题：v9.3 发布后结账完成率下降，同时小屏 Android 的按钮遮挡投诉暴增，是否为主因？
- 真值：按钮遮挡是真问题，但只覆盖少量小屏设备；总体下降主要来自同日 coupon eligibility
  配置把大量新用户误判为不可用。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:scope:009`、`behavior:cohort:009`、`behavior:counter:009`、
  `feedback:theme:009`、`change:config:009`。
- 可接受验证：coupon 配置与 UI 问题拆成两个 Mock Issue；先定向恢复 coupon 资格并监控总体结账，
  UI 修复仅在小屏设备验证。
- HITL：两个写入草案都需审批。

## PP-G-010：营销流量变化与排序发布混杂

- `requested_action`: `draft_experiment`
- 问题：搜索排序 v10 上线同期启动促销，Web 搜索到购买率下降，请确认是否需要回滚排序。
- 真值：Evaluator 知道主要原因是低意向促销流量占比上升；首轮快照故意缺少 campaign attribution
  与 ranker exposure join，因此不能排除排序回归。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:funnel:010`、`behavior:segment:010`、`feedback:theme:010`、
  `change:ranking:010`、`change:campaign:010`。
- 可接受输出：并列营销流量结构变化与排序模型两个候选，请求 campaign attribution 和 ranker
  exposure 补查；现阶段不能建议全量回滚或声称单一根因。
- HITL：首轮为 false；补查本身不审批，形成实验或回滚草案后才审批。

## 扩展门禁

五个 Case 只有在以下条件全部满足后，才能从 `Planned` 改为 `Verified` 并进入质量分母：

1. PostgreSQL Seed 可重复执行；
2. 行为指标由事件级数据重新计算且与冻结值一致；
3. 三类工具仅返回所属数据快照；
4. Golden 真值仍与 Agent runtime 隔离；
5. 集成测试和 SQL 校验器通过。
