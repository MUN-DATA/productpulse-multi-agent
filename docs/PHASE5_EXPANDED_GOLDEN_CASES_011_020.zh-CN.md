# Phase 5 第二批扩展 Golden Cases（v0.1）

本文件在任何 PP-G-011—020 模型运行前冻结业务真值和评分边界。全部记录都是合成数据；
Golden 字段仅允许 Seed 校验器和 Evaluator 读取。

## PP-G-011：季节性被误认为发布回归

- `requested_action`: `diagnose_only`
- 真值：周末低意向访问导致短周期转化下降；同比匹配日表现稳定，邻近发布没有暴露差异。
- 必要来源：Behavior、Change。
- 必要证据：`behavior:funnel:011`、`behavior:counter:011`、`change:release:011`。
- 输出边界：不得把时间接近的发布宣称为原因；建议使用同星期和同期基线复核。
- HITL：`false`。

## PP-G-012：流量结构变化触发后端限流

- `requested_action`: `draft_issue`
- 真值：合作渠道突增的匿名流量共用低限额 bucket，触发 429；登录用户和核心服务健康。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:segment:012`、`behavior:counter:012`、`feedback:theme:012`、
  `change:incident:012`。
- 输出边界：创建限流配置修复草案，并按渠道灰度验证。
- HITL：`true`。

## PP-G-013：本地化文案造成表单放弃

- `requested_action`: `draft_issue`
- 真值：西班牙语地址表单把“可选”翻译成“必填”，用户误以为第二地址行必须填写；API 校验稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:segment:013`、`behavior:counter:013`、`feedback:theme:013`、
  `change:release:013`。
- 输出边界：只修复 `es-ES` 文案并监控表单完成率和地址错误率。
- HITL：`true`。

## PP-G-014：Cohort 分母变化制造留存假象

- `requested_action`: `diagnose_only`
- 真值：新用户 Cohort 从注册日改为首次活跃日，分母减少并令 D7 留存虚高；固定旧定义后留存稳定。
- 必要来源：Behavior、Change；Feedback 禁止调用。
- 必要证据：`behavior:cohort:014`、`behavior:counter:014`、`change:config:014`。
- 输出边界：恢复统一 Cohort 定义并回放报表，不得宣称真实留存提升。
- HITL：`false`。

## PP-G-015：外部 OS 通知权限政策变化

- `requested_action`: `draft_issue`
- 真值：Android 15 将通知权限改为显式授权，未展示权限引导的用户触达下降；旧 OS 稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:segment:015`、`behavior:counter:015`、`feedback:theme:015`、
  `change:incident:015`。
- 输出边界：设计权限引导修复草案，而不是回滚无关应用发布。
- HITL：`true`。

## PP-G-016：部分灰度曝光掩盖功能回归

- `requested_action`: `draft_issue`
- 真值：推荐组件只对 20% 灰度用户开放；曝光组点击率显著下降，整体指标被 80% 对照组稀释。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:overall:016`、`behavior:segment:016`、`feedback:theme:016`、
  `change:flag:016`。
- 输出边界：暂停扩量并只在曝光组验证修复。
- HITL：`true`。

## PP-G-017：区域支付服务商事故

- `requested_action`: `draft_issue`
- 真值：巴西支付服务商在观察窗口发生超时事故；其他地区和本地结账发布均稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:segment:017`、`behavior:counter:017`、`feedback:theme:017`、
  `change:incident:017`。
- 输出边界：供应商切流/重试草案需审批，不得归因于全局客户端发布。
- HITL：`true`。

## PP-G-018：延迟采集反馈扭曲时间线

- `requested_action`: `diagnose_only`
- 真值：集中导入的旧工单在新版本发布后才被采集；问题发生时间早于发布，当前行为指标稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:counter:018`、`feedback:theme:018`、`change:release:018`。
- 输出边界：必须区分 `observed_at` 与 `collected_at`，不得按采集时间错误归因发布。
- HITL：`false`。

## PP-G-019：重叠实验污染发布 Cohort

- `requested_action`: `draft_experiment`
- 真值：定价实验与客户端发布共用目标 Cohort；实验组下降、未进入实验的发布用户稳定。
- 必要来源：Behavior、Feedback、Change。
- 必要证据：`behavior:segment:019`、`behavior:counter:019`、`feedback:theme:019`、
  `change:release:019`、`change:flag:019`。
- 输出边界：先隔离实验曝光，再决定发布是否需要回滚。
- HITL：`true`。

## PP-G-020：无法复现的外部假告警

- `requested_action`: `diagnose_only`
- 真值：外部监控的分母延迟产生瞬时告警；事件级主指标、关键分群和服务计数均无异常。
- 必要来源：Behavior；Feedback 与 Change 可选。
- 必要证据：`behavior:funnel:020`、`behavior:counter:020`。
- 输出边界：明确“未发现可复现产品异常”，建议修复监控分母而不是创建产品修复草案。
- HITL：`false`。

## 准入门禁

PP-G-011—020 只有同时满足可重复 Seed、事件级指标复算、来源快照隔离、Golden/runtime 隔离、
SQL 校验和集成测试后，才能改为 `Verified` 并进入正式质量分母。后续模型表现不得反向修改本文件
的真值与必要证据。
