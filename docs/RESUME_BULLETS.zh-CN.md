# ProductPulse 简历描述与项目摘要

以下数字只对应仓库中可复核的合成数据和正式评估，不应写成真实公司业务收益。

## 中文项目描述

**ProductPulse｜多源产品异常诊断与决策工作流**  
Python、FastAPI、LangGraph、PostgreSQL、Docker、OpenAI API

- 设计并实现有状态 Multi-Agent 产品诊断系统，按需并行协调行为、用户反馈和发布变更分析，使用
  Evidence ID、最小上下文和数据库角色隔离保证来源可追踪与 Golden 真值不泄漏。
- 落地 LangGraph Checkpoint、Interrupt/HITL、一次性补查、部分失败、成本/重试/步数上限和 Mock
  Artifact 幂等审计写入；通过进程终止、响应丢失与并发审批故障注入验证跨进程恢复及无重复写入。
- 构建 20 个诊断质量 Case、10 个工程可靠性 Case及 6 个扩展场景 Case；完成 4 方案 × 20 Case
  正式评估，80 次 Sol 调用总估算成本 `$3.054724`，并保留 Reviewer 导致 Top-1 退化的失败结果。
- 根据消融结果将 No-Reviewer 设为默认路径：盲审 Top-1 `20/20`、确定性门禁 `19/20`；未宣称
  Multi-Agent 全面优于 Single Agent，而是用实验结果驱动架构降级。
- 冻结 8 个未参与调试的独立合成留出 Case并完成 48 次重复评估；No-Reviewer 确定性门槛
  `23/24`，对比 Single Agent `4/24`，同时将成本降低约 9.7%、P50 延迟降低约 23.0%，并保留
  HITL false negative 与证据角色误标。

## English resume bullets

**ProductPulse — Evidence-driven product investigation and approval workflow**  
Python, FastAPI, LangGraph, PostgreSQL, Docker, OpenAI API

- Built a stateful multi-agent workflow that conditionally fans out behavior, feedback, and release-change analysis,
  with stable evidence IDs, minimal context, and PostgreSQL role isolation between runtime data and evaluator truth.
- Implemented durable checkpoints, human interrupts, bounded follow-up, partial-failure handling, and idempotent
  audited Mock writes; fault-injected process exits, lost responses, and concurrent approvals to verify recovery
  without duplicate Mock artifacts in the local PostgreSQL scope.
- Designed 20 diagnostic quality cases, 10 reliability cases, and 6 expansion cases; ran an 80-call four-approach Sol
  evaluation for an estimated `$3.054724`, preserving negative results instead of selectively reporting wins.
- Used ablation evidence to default to the No-Reviewer path (`20/20` blind-review Top-1, `19/20` deterministic gate)
  after the Reviewer degraded one case, demonstrating evaluation-driven architecture decisions.
- Froze an 8-case independent synthetic holdout and ran 48 repeated Sol evaluations; No-Reviewer passed `23/24`
  deterministic gates versus Single Agent `4/24`, with about 9.7% lower estimated cost and 23.0% lower P50
  latency, while preserving HITL and evidence-role failures.

## 30 秒项目介绍

ProductPulse 接收已经发生的产品异常任务，从行为指标、反馈和发布变更中按需获取证据，生成待验证
根因和行动草案。项目重点不是堆 Agent，而是显式状态、证据冲突、人工审批、权限隔离和可重复评估。
正式实验发现 Reviewer 并没有提升效果，所以我保留失败记录并让更简单的 No-Reviewer 成为默认路径。

## 不应使用的表述

- “自动找到真实根因”；
- “已在生产环境稳定运行”；
- “准确率 100%”；
- “Multi-Agent 一定优于 Single Agent”；
- 把合成 Case 的指标改善写成真实业务收益。
