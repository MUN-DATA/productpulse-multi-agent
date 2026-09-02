# Phase 5：正式评估（In Progress）

## 1. 本阶段回答的问题

Phase 5 不以“证明 Multi-Agent 更好”为目标，而是回答：在什么任务类型、质量收益、成本和延迟
条件下，完整 Multi-Agent 值得保留；如果增益不稳定，则按已冻结的降级规则简化架构。

## 2. 入口状态与第一道门禁

- Phase 2 Single-Agent v0.1 与 Phase 4 Multi-Agent v0.1 结果保持冻结。
- Reviewer v0.2 已通过离线和 PostgreSQL 集成测试，但尚未完成真实模型复验。
- 第一项付费门禁是使用相同五个核心 Case 对 Reviewer v0.2 执行真实 Sol 批次；该批次只是
  候选版本验证，不是完整 Phase 5 对照结论。
- 候选通过必须同时满足：五 Case 工程运行完成、确定性门槛无明显退化、PP-G-004 人工 Top-1
  修正、其余四 Case 人工语义质量无明显回归，并保存成本、延迟、Token 与失败结果。

真实调用脚本为 `scripts/run_phase5_multi_agent_candidate.py`。缺少 `--execute` 必须拒绝运行；
任何真实批次仍需用户明确授权。

## 3. 四种方案

- Direct LLM：只接收公开任务描述，无工具、无内部数据，只作为猜测/幻觉下限。
- Single Agent：主要公平 Baseline，拥有与 Multi-Agent 相同的证据工具和数据快照。
- Multi-Agent：Coordinator、专业调查、独立 Reviewer 与确定性 Planner。
- No-Reviewer：保留 Coordinator、专业调查、证据聚合和最终输出，移除独立 Reviewer，用于检验
  Reviewer 是否带来可重复增益。

Direct LLM 单独报告。Single Agent、Multi-Agent 与 No-Reviewer 必须通过代码契约校验以下字段一致：

- 模型与 reasoning effort；
- Case 集与每个 Case 的数据快照；
- 工具契约与内部证据可见性；
- 最终 `DiagnosisReport` JSON Schema；
- 单次预算、超时和重试策略。

Prompt 与内部步骤允许因架构职责不同而不同，但不得向某一种方案额外提供 Golden 真值或额外证据。

## 4. 固定协议 v0.1

`app/evaluation/phase5.py` 已实现：

- 四种 Approach 的显式枚举；
- `DiagnosisReport` Schema SHA-256 指纹；
- Case 与数据快照一一对应校验；
- 三种 Agent 方案的公平性字段比较；
- Direct LLM 无工具、无内部数据边界；
- 确定性通过率、证据/来源覆盖、HITL、成本、Token、P50/P95 的聚合。

人工语义评分不得被自动聚合替代。Top-1/Top-3、引用蕴含、无依据结论和冲突识别仍需盲复核。

## 5. Case 扩展策略

正式套件目标为 30—50 个版本化 Case，分两层实现：

1. 诊断质量层：从五个核心场景扩展任务表达、群体、地区、设备、干扰变更和非发布因素；需要
   明确 Golden 真值及可重建数据，才能计入模型质量结论。
2. 工程可靠性层：来源失败、瞬时重试、超时、无需 HITL、拒绝写入、重复审批、冲突重放和
   Checkpoint 恢复；默认用确定性 Model Double 和故障注入，避免为可靠性测试支付模型费用。

不得用多个仅改写措辞的 Case 假装成独立业务样本，也不得把工程回归 Case 与诊断准确率混为一个
分母。扩展 Case 的具体真值和 Seed 需在 Candidate 门禁后冻结。

## 6. 当前完成与剩余门禁

已完成：

- Phase 5 进入状态与 Reviewer v0.2 Candidate 门禁定义；
- 公平比较代码契约、输出 Schema 指纹和汇总器；
- Candidate 受控脚本；
- Direct LLM 无工具/无内部数据路径及证据 ID 禁止规则（离线 Verified）；
- No-Reviewer 调查聚合、单次综合、统一输出与 HITL 路径（离线 Verified）；
- 发现并记录旧 Phase 4 artifact 的 `approach` 元数据错误，新导出改为必须显式填写。
- Ruff 与全量 `94 passed`。

仍需完成：

- Reviewer v0.2 真实五 Case Candidate 批次与人工复核；
- 30—50 Case 的版本化数据/故障套件；
- Direct LLM 与 No-Reviewer 的受控真实批次脚本及结果；
- 三种 Agent 方案的正式公平批次；
- 盲人工复核、分层报告、成本/延迟对比和架构 Go/No-Go 结论。

在上述门禁完成前，Phase 5 状态保持 `In Progress`。
