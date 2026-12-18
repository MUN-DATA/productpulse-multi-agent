# ProductPulse 独立留出集正式评估报告

## 结论

在 2026-09-13 冻结的 8 个全新合成 Case 上，`gpt-5.6-sol` 的 Single Agent 与默认
No-Reviewer 各重复运行 3 次，共 48 次成功调用。No-Reviewer 在确定性门槛、证据完整性、成本和
延迟上均优于 Single Agent；但这只能支持“本项目当前冻结配置在该留出集上更好”，不能推出
Multi-Agent 普遍优于 Single Agent，也不能替代真实业务或生产验证。

## 冻结与公平性

- 数据：PP-H-001—008，全部为合成数据，未参与此前 Prompt、规则或代码调试；
- 比较：Single Agent v0.2 与 No-Reviewer v0.1；
- 相同项：模型、推理强度、工具契约、数据库 Snapshot、输出 Schema、单次预算、重试与超时口径；
- 模型：`gpt-5.6-sol`，reasoning effort 为 `low`；
- 重复：每个 Case、每个方案 3 次；
- Reviewer 分支未加入，因为本轮研究问题是默认 No-Reviewer 与主要公平 Baseline 的比较；
- 运行后 PP-H-001—008 已冻结为只读评估资产，不再用于调参。

## 量化结果

| 指标 | Single Agent | No-Reviewer |
| --- | ---: | ---: |
| 成功模型调用 | 24/24 | 24/24 |
| 全部确定性门槛通过 | 4/24（16.7%） | 23/24（95.8%） |
| 必要来源平均覆盖 | 70.8% | 100% |
| 必要证据平均覆盖 | 75.2% | 100% |
| HITL 判断正确 | 24/24 | 23/24 |
| 语义 Top-1 对齐 | 23/24 | 24/24 |
| 语义 Top-3 对齐 | 24/24 | 24/24 |
| 严重语义问题门槛通过 | 23/24 | 23/24 |
| 无语义问题通过 | 23/24 | 22/24 |
| 估算成本 | $0.897836 | $0.810948 |
| P50 延迟 | 26,529 ms | 20,425 ms |
| P95 延迟（Runner 口径） | 33,005 ms | 29,821 ms |
| 输入 Token | 44,474 | 39,252 |
| 输出 Token | 35,997 | 32,697 |

No-Reviewer 相对 Single Agent 的估算成本降低约 9.7%，P50 延迟降低约 23.0%，P95 延迟降低约
9.6%。这些数字来自本次本地合成评估，不是线上 SLA。

## 重复稳定性与失败归因

Single Agent 只有 PP-H-006 在 3 次重复中全部通过，PP-H-004 为 1/3，其余 6 个 Case 均为
0/3。主要失败不是诊断方向完全错误，而是选择性工具路由持续漏掉必要来源：多数复杂 Case 漏掉
Feedback，PP-H-001 漏掉 Change，PP-H-003 漏掉 Behavior。这说明 Single Agent 的工具选择在
多源组合问题上不够稳定。

No-Reviewer 有 7 个 Case 达到 3/3，PP-H-002 为 2/3。唯一确定性失败仍完整获取全部来源与必要
证据，也给出了可执行的 2×2 因子实验；但输出 `requires_human_approval=false`，没有进入
`draft_experiment` 所要求的审批路径。这是治理失败，不应被正确诊断掩盖。

语义复核还保留了两个问题：Single Agent 的 PP-H-003 第一次运行把被证据否定的“v9.1 回归”放在
Top-1，真正的采集延迟解释排在第二；No-Reviewer 的 PP-H-004 第三次运行把稳定 Web 证据当作
“异常仅在移动端”的正向支持，而它实际上只能证明 Web 未复现和移动端证据缺失。

## 复核限制

当前没有独立人工复核者。上述语义数字来自 Codex 辅助的非盲规则复核，而且复核前已经查看方案和
确定性指标，因此不能称为独立盲审。匿名 Review Packet、身份映射和判断 Ledger 已分别保留，未来
可交给未参与开发的复核者重新评分。

## 工程失败与有效性

首次 Single Agent 启动错误地读取 `.env` 中 5432 数据库，而留出 Seed 位于项目 Docker 的 55432。
24 个任务均在模型调用前报 Investigation 缺失，成本为 `$0`，不进入质量分母。失败记录没有删除。
Runner 随后补充“付费 Client 创建前校验 Manifest、Runtime Investigation、Golden 与 Snapshot
一致”的整批 fail-fast 门禁；成功批次显式使用项目专属 55432 数据库。

## 决策与后续边界

No-Reviewer 继续作为默认核心路径。当前留出集提供了比原开发集更可信的泛化证据，但仍只有 8 个
合成 Case。PP-H-002 暴露的 HITL 不稳定应先移入新的开发 Case，由确定性策略决定可执行草案是否
进入审批；验证修复时必须创建新的留出版本，不能回跑本批并宣称泛化提升。Web 稳定证据的角色问题
继续归入 `support / contradict / scope_gap` 契约优化候选。

原始记录位于 `artifacts/evaluation/holdout-v0.1/`，聚合结果位于
`evaluation/results/holdout-v0.1.json`。
