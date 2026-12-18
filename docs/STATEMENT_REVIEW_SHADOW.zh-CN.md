# 观察陈述审阅：最小离线链路

2026-11-23。Implemented；10项边界测试与一次本地模型开发冒烟Verified。
质量泛化、减少人工工作量和生产适用性未验证。

## 三个问题的处理边界

1. 共同盲点：不采用投票通过，不把supported自动提升成事实。三类输出均为review_required，
   保留原文、原始记录ID和模型建议。失败/超时/非法输出为unavailable，无重试、不改审批。
   这隔离错误建议的自动副作用，不代表模型语义已修复，也不消除人的自动化偏信风险。
2. 模板泛化不足：停止盲目重训。冻结adapter不变，只做一条开发链路冒烟。
   短表达dry-run样本预测refuted正确，与历史较长同类错误不同，但命题与证据同时变化，
   不能据此作单因素因果归因或报告独立测试提升。下一步应做配对表达诊断，而非增加epoch。
3. 业务任务脱节：明确接在DiagnosisReport.known_facts的显式引用上，输出独立审阅记录。
   不输入hypotheses，不映射supported到根因support，不输出requires_human_approval。
   known_facts若被上游错误填入因果句，当前并不能自动可靠识别，因此全部结果仍为非权威提示。

## 输入输出和模块

`app/analytics/statement_review.py`接受DiagnosisReport、EvidenceEnvelope和FactCitation。
引用必须提供known_facts下标与证据ID；所有引用先校验，未知ID/越界/重复直接拒绝，
调用最多8次、零重试。只读副本传给分类器；原report、evidence不被修改。
每个提示有陈述、证据原文、source_record_ids、model_suggestion、状态和原因。
这里没有事实真实性验证；证据应由同一调查的Repository/Tool提供。

`experiments/evidence_relation_classifier/statement_shadow.py`提供可运行的本地CLI：
离线JSON输入report/evidence/citations，固定首seed模型与Prompt，先核验模型/资产哈希，
外部子进程180秒硬上限，最多8对64token生成。超时由subprocess.run终止并等待子进程，
不是仅停止等待后台推理。没有数据库、网络API或业务写入。
支持范围严格限于原模型的platform/region/cohort字符串scope；不为缺字段发明默认值。
证据角色、limitations、provenance、Golden字段不进入模型输入。
claim的scope/window由证据适配，尚非用户独立声明范围的校验器，不能用于跨范围事实认证。

当前CLI是显式离线审阅，不是默认FastAPI/生产API；不读取其他项目或修改原报告。
未提供校准置信度、自动采纳、自动因果检测或生产权限边界，不能宣称完整产品集成。

## 验证结果

```sh
.venv/bin/pytest tests/test_statement_review.py tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check app/analytics/statement_review.py experiments/evidence_relation_classifier/statement_shadow.py tests/test_statement_review.py
git diff --check
```

97项测试通过（包含10项新测试）；Ruff/diff通过。未声称全仓库数据库测试通过。
测试包括错误supported仍需复核、三类建议不改报告/审批、预先引用校验、预算为0、
非法输出、异常脱敏、超时无重试、模型payload不含角色提示和进程超时记录。

本地真实冒烟：outputs/statement-shadow-20261123/input.json与result.jsonl。
已知开发构造“变更已提交”+“Dry run, no database transaction committed.”；
冻结首seed输出refuted，review_required，changes_diagnosis=false、changes_approval=false。
1次本地调用、0次新训练、0付费API；不计入此前36条首次冻结测试成绩。
输出原文、输入哈希、adapter哈希与完成标记均落盘。

复现需要新输出路径，不能覆盖已有结果：

```sh
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 .venv-ft/bin/python -m experiments.evidence_relation_classifier.statement_shadow run INPUT.json NEW_OUTPUT.jsonl
```

## 尚需验证

模型泛化问题仍In Progress。禁止把仅“错误建议没有自动写入”包装成模型质量修复。
下一最小任务：固定权重，在新的开发表达中分别只改变否定语句、优先来源、旧记录干扰，
对比基座与LoRA的关系判断；随后用真实工具输出形成审阅样本，记录错误提示和人工核查收益。
只有这一步证明用途，再决定数据干预或正式可选集成。独立新测试与生产接入仍Planned。

理解检查：错误supported为什么仍须核对？known_facts字段为什么不能保证语句没有因果含义？
为什么一次短表达正确不能证明原长表达失败已修复？
