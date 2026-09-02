# Phase 4：Reviewer 与 HITL（Verified v0.1）

## 当前已实现并验证

- `EvidenceReviewer` 与独立 `ReviewerModel` 契约；Reviewer 只接收运行时任务和证据包，不读取 Golden。
- 证据引用白名单：支持/反对 evidence ID 必须真实存在于本次调查结果。
- 中/高置信假设必须有支持证据，并记录反证或明确的信息缺口。
- 禁止“已证明导致”等未经验证的强因果措辞。
- 补查契约最多一项；阻塞性缺口会阻止 Planner 提前进入 HITL。
- 补查请求由最小权限 Writer 落库，执行器合并新增证据后只回到 Reviewer 一次；第二轮仍不足即停止。
- `ExperimentPlanner` 确定性决定审批：`diagnose_only` 永不审批；草案只有在不存在阻塞缺口时才审批。
- LangGraph `interrupt()` 生成预览，`Command(resume=...)` 支持批准和拒绝两条恢复路径。
- PostgreSQL Checkpoint 支持关闭连接后重新构图并恢复同一审批线程。
- 批准后才创建 Mock Issue/实验草案；拒绝只保留审计且零草案写入。
- 审批和补查均支持幂等重放；相同请求不重复写，不同内容的冲突重放会被拒绝。

真实 `StructuredReviewerModel` 已实现，复用 Phase 2 的 OpenAI Responses API 严格 JSON Schema、
重试和批次成本断路器；离线验证及真实 Sol 五 Case 均已完成。

## 当前验证

```bash
.venv/bin/ruff check .
.venv/bin/pytest
```

结果：Ruff 通过，`82 passed`。新增测试覆盖无效引用、`diagnose_only`、阻塞缺口、一次补查
与二次审查、Interrupt、批准/拒绝恢复、跨连接 PostgreSQL 恢复、幂等写入和冲突重放。

Multi-Agent Runner 已记录 Reviewer 每轮的 Token、估算成本、尝试次数和延迟；等待审批的运行
在 Trace 中标记为 `interrupted`。受控脚本固定 Sol、`$1.00` 总成本上限，且缺少 `--execute`
会拒绝运行。

## 真实 Sol 五 Case 结果

- 确定性门槛：5/5；required source/evidence coverage 均为 100%；HITL 5/5。
- 人工 Top-1：4/5；Top-3/正确克制：5/5；Feedback 引用与主要冲突识别均为 5/5。
- PP-G-005 正确保留两个候选并拒绝 HITL；PP-G-004 虽识别正确主因，但把局部崩溃列在第一条，记为 Top-1 失败。
- 总成本 `$0.371184`，P50 延迟 36,962 ms；相对 Single Agent 成本约 +70.5%，P50 延迟约 +50.6%。
- 完整人工复核位于成功批次的 `MANUAL_REVIEW.zh-CN.md`。

Phase 4 在首版五 Case 合成数据与固定 Sol 配置范围内标记为 `Verified`。这表示 Reviewer/HITL
闭环可运行且已记录真实结果，不代表 Multi-Agent 全面优于 Single Agent。Phase 5 仍需扩大固定集、
完成 Direct LLM 与 No-Reviewer 消融，并检验增益是否稳定。

## v0.2 排序优化（离线 Verified）

针对 PP-G-004 的人工 Top-1 排序失败，Reviewer v0.2 将证据置信度与主要异常解释力分开。
每个候选必须声明其是主要候选、局部贡献、备选或不太可能，并单独声明群体覆盖、指标解释力及
排序理由。确定性 Python 排序器不信任模型的原始列表顺序，也不只按 confidence 排序。

通用回归测试证明：high-confidence 但 `partial + indirect + contributing_issue` 的窄范围问题，
会排在 `full + direct + primary_candidate` 的广泛候选之后。PostgreSQL HITL/幂等写入集成测试
仍通过。v0.1 结果保持冻结；v0.2 尚未付费复验，不能宣称真实 Top-1 已从 4/5 提升。

问题详情记录在 `docs/ENGINEERING_ISSUE_LOG.zh-CN.md` 的 `PP-ISSUE-002`。
