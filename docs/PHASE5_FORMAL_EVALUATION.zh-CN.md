# Phase 5：正式评估（Verified）

## 1. 本阶段回答的问题

Phase 5 不以“证明 Multi-Agent 更好”为目标，而是回答：在什么任务类型、质量收益、成本和延迟
条件下，完整 Multi-Agent 值得保留；如果增益不稳定，则按已冻结的降级规则简化架构。

## 2. 入口状态与第一道门禁

- Phase 2 Single-Agent v0.1 与 Phase 4 Multi-Agent v0.1 结果保持冻结。
- Reviewer v0.3 已通过离线、PostgreSQL 集成和五 Case 真实模型 Candidate 验证。
- 已完成的五 Case 付费门禁只是候选版本验证，不是完整 Phase 5 对照结论。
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

机器可读目录为 `evaluation/suites/phase5-v0.1.json`，准入模型为 `app/evaluation/suite.py`。
当前目录包含 30 个有独立变化轴的条目：20 个诊断质量 Case、10 个工程可靠性 Case。目前
PP-G-001—020 共 20 个诊断 Case 已冻结真值和可重建快照并允许进入质量分母；PP-R-001—010
共 10 个确定性工程 Case 已验证并绑定具体测试证据，但不进入诊断质量分母。当前没有 Planned
Case。校验器会拒绝：

- 少于 30 或多于 50 个条目的正式目录；
- 重复 Case ID/版本；
- 把工程故障 Case 混入诊断质量分母；
- 把未冻结真值或数据快照的 Planned Case 提前计入结果。

这套校验在设计时用于区分“边界已定义”与“Case 已验证”；当前 30 个条目已经逐项达到各自层级
的 Verified 门槛。

## 6. 补查路由策略

`follow-up-routing-v0.1` 使用确定性路由：仅当补查返回此前不存在的新 Evidence ID 时，才执行
第二轮 Reviewer。零新增或只返回重复证据时，非阻塞补查沿用首轮报告进入审批，阻塞补查则保持
证据不足并结束，不得提前触发 HITL。该策略已通过离线和 PostgreSQL 回归测试，但改变了 v0.3
的调用链，正式付费比较前仍需确认减少一轮 Reviewer 没有造成语义质量退化。

## 7. 完成状态与出口结论

已完成：

- Phase 5 进入状态与 Reviewer v0.2 Candidate 门禁定义；
- 公平比较代码契约、输出 Schema 指纹和汇总器；
- Candidate 受控脚本；
- Direct LLM 无工具/无内部数据路径及证据 ID 禁止规则（离线 Verified）；
- No-Reviewer 调查聚合、单次综合、统一输出与 HITL 路径（离线 Verified）；
- 发现并记录旧 Phase 4 artifact 的 `approach` 元数据错误，新导出改为必须显式填写。
- `follow-up-routing-v0.1` 零新增证据短路及重复证据去重（离线和数据库测试 Verified）；
- 30 Case 双层目录及质量分母准入校验（Implemented）；
- PP-G-006—010 Golden 真值、42,010 条事件级 Seed、工具隔离与 SQL 校验（Verified）；
- PP-R-001—003 三类来源失败隔离、PP-R-004 临时错误恢复、PP-R-005 有界失败及聚合用量
  （Verified）；
- PP-R-006—010 的 Checkpoint 恢复、拒绝零写入、重复审批幂等、冲突重放审计和预算熔断
  （Verified）；
- 正式二十 Case 三方案离线预检已冻结 Sol、reasoning effort、工具、Schema、快照、重试、单次预算
  与整批成本上限；数据库快照一致，且预检不会读取 API Key 或调用模型；
- PP-G-011—020 Golden 真值、63,530 条事件级 Seed、工具隔离、路由和时间语义（Verified）；
- 四方案正式批次 Runner 已实现：显式 `--execute`、显式金额、分块运行、共享 Session Cost Guard、
  失败响应保留、独立 Trace 身份和统一结果 Schema；
- 方案身份隐藏的盲审包生成器（离线 Verified）；
- 四方案 Sol 二十 Case 正式批次共 80 次成功运行，总成本 `$3.054724`；
- 80 项方案身份隐藏语义复核、完整覆盖校验和自动解盲聚合（Codex 工作会话手工 Rubric，
  非独立人类标注实验）；
- 分层正式报告、失败分析和架构 Go/No-Go 决策；
- Ruff 与当前全量 `153 passed`。

### Reviewer v0.2 Candidate 实测（2026-09-03）

- Sol 五 Case 批次成本 `$0.277676`，低于 `$1.00` 授权上限。
- PP-G-001/003/004 确定性通过；PP-G-002 本地 ReviewDraft 校验失败；PP-G-005 必要证据覆盖
  0.8，因此全五 Case 确定性为 3/5。
- PP-G-004 人工 Top-1 已正确将 reminder 配置排在局部崩溃之前，说明排序修复方向有效。
- 已完成的四个 Case 人工 Top-1/正确克制为 4/4，但 PP-G-002 无最终报告，不能报告为 5/5。
- Candidate 门禁结论：`Failed`；v0.2 不冻结为正式对照版本。
- 完整结果与人工复核位于
  `artifacts/evaluation/phase5-multi-agent-candidate/20260903T024050543050Z/`。
- Reviewer v0.3 已完成通用修复与真实复验：假设至少一条支持证据，且范围/指标排序依据必须
  引用对应行为证据；同时补齐付费响应本地校验失败时的 usage 与原始输出持久化。

### Reviewer v0.3 Candidate 实测（2026-09-03）

- Sol 五 Case总成本 `$0.489188`；工程完成、确定性门槛、人工 Top-1/正确克制和 HITL 均为 5/5。
- PP-G-002 结构失败与 PP-G-005 必要证据遗漏均消失；PP-G-004 继续正确把 reminder 配置排第一。
- PP-G-004 仍有一处 hypothesis-relative evidence role 误标，作为人工语义失败保留。
- 五 Case 全部进行了两轮 Reviewer；无新增证据和非阻塞补查仍触发第二轮，是成本/延迟风险。
- P50/P95 延迟为 54,253/116,635 ms；相对 Phase 4 v0.1 成本约 +31.8%、P50 约 +46.8%。
- 决策：v0.3 冻结为带已知限制的正式评估候选，不再围绕同五 Case 调 Prompt，避免开发集过拟合。
- 原始结果与人工复核位于
  `artifacts/evaluation/phase5-multi-agent-candidate/20260903T031035113137Z/`。

### 正式二十 Case 结论（2026-09-08）

- Direct LLM / Single Agent / Multi-Agent / No-Reviewer 的确定性通过分别为
  `0/20`、`6/20`、`14/20`、`19/20`；
- 盲审 Top-1 分别为 `11/20`、`20/20`、`19/20`、`20/20`；
- No-Reviewer 成本与 P50/P95 也优于其余 Agent 方案；
- Reviewer v0.3 未证明独立质量增益，并在 PP-G-007 造成 Top-1 排序退化；
- 架构决策：No-Reviewer 为下一阶段默认核心候选，Reviewer 降为实验分支。

完整口径、成本、失败 Case 与限制见 `docs/PHASE5_FORMAL_EVALUATION_REPORT.zh-CN.md`。Phase 5
出口条件已满足并标记为 `Verified`；多随机种子复验和 Reviewer 重设计属于后续成熟度工作，
不阻塞 Phase 5 完成。
