# ProductPulse 面试 Q&A（第一版）

## 1. 为什么要做 Multi-Agent，而不是一个大 Prompt？

核心价值不是角色数量，而是权限、上下文和失败边界。Behavior 只读指标，Feedback 保留原始反馈 ID，
Change 只处理发布与配置时间线；Coordinator 按需路由，未被选择的 Agent 不获得上下文或成本预算。
但正式评估也证明 Multi-Agent 不一定更准，因此 Single Agent 是公平主 Baseline。

## 2. 为什么使用 LangGraph？

任务存在并行调查、部分失败、有限补查、条件分支、人工中断和跨连接恢复。固定 Chain 很难清晰表达
这些状态转换。LangGraph 的价值是把状态和路由显式化，而不是让 Agent 无限自主循环。

## 3. 如何避免 Golden Case 泄漏？

Runtime 与 Golden 真值位于不同 schema，并由相反权限的数据库角色读取。Agent 工具只能使用
runtime reader；Evaluator 在运行结束后读取 Golden 数据并评分。测试会主动验证双方越权失败。

## 4. 如何控制幻觉和错误动作？

证据必须引用稳定 ID；指标由 SQL 和 Python 重算；时间接近不能直接作为因果；输出只能写成待验证
假设。审批、预算、重试、超时、最大步骤、幂等与数据库写权限全部不交给 LLM。

## 5. 为什么 Reviewer 被降级？

20 Case 正式评估中，Reviewer 将宽泛漏斗定位排在更具体且多源支持的根因之前，使完整 Multi-Agent
Top-1 为 19/20，而 Single Agent 和 No-Reviewer 为 20/20。为了避免在同一测试集上继续调参过拟合，
项目保留结果，把 Reviewer 设为实验分支。

## 6. Checkpoint 和普通数据库日志有什么区别？

日志用于审计发生了什么；Checkpoint 保存图执行所需的状态，使 Interrupt 后可以从同一 thread 恢复。
ProductPulse 将 Checkpoint 放在独立 schema 和角色中，既可恢复，又不能越权读取业务证据或 Golden
真值。

## 7. 这个项目达到生产级了吗？

它具备生产导向的边界设计和可复现工程能力，但不能声称经过生产验证。目前数据是合成的，没有真实
身份治理、组织权限接入、线上告警、SLA、云部署和真实业务效果。更准确的说法是“production-minded,
synthetic-data verified portfolio project”。

## 8. 如果继续做，优先级是什么？

先接匿名化真实历史样本和 shadow mode，建立独立 holdout 集与线上观测，再做身份权限、告警、
可观测性和部署。不会优先继续增加 Agent 或堆复杂 RAG。
