# 关系表达多样性调整：匹配对照开发实验

> 结果更新：两臂训练与576次开发预测已正常完成，Journal哈希与计数核验通过。
> control的Dev/Hard Dev F1为0.9582/0.8571，diverse为0.8265/0.7782；替换方案未证明增益，
> 不予采用。control虽通过原反驳/范围门槛，但Hard Dev support Recall仅0.50。
> 随后的[限时推理诊断](FINE_TUNING_STOP_LOSS_DIAGNOSTIC.zh-CN.md)仍失败，继续训练与集成
> 已设Deferred。下文启动状态保留为历史设计记录。

## 调整内容

根据固定权重下的证据改写诊断，优先验证训练关系表达是否过窄。
不增加训练行数、不改变四类比例、不改开发/冻结测试真值。

- 原始训练总数1024、96个家族、四类各256条保持不变；
- 替换352条训练观察文本，保留其原来源与家族；其余672条保持不变；
- 机制执行顺序使用8组正反配对表达，每个家族同时包含支持与反驳；
- 回滚结果使用4组恢复/未恢复的配对表达；
- 共有24个带关系标签的新增表达模板，但没有新增独立家族；
- 仍不向模型传入limitations、真值或改写元数据。

示例：“前置处理成功，该步骤执行时失败”与“前置处理失败，该步骤被跳过”。
二者共享词汇而改变事件关系，减少简单看到“失败”就预测support的机会。

部分改写具体化了原始合成观察，属于保持标签的**合成观察替换**，不伪称逐事实等义的同义改写。
例如原始反馈中的上游超时描述改成明确的执行顺序记录，可能同时改变证据明确程度。
所以效果只能归于这项替换方案，不能拆成“纯语言多样性”独立收益。
来源类型、范围、时间、假设与标签不改变；来源追溯在ancestry.json中逐条保留。
这些文本由Codex编写和复核，未经过独立人工标注审查。

## 公平对照与资源边界

两臂均从固定Qwen3-1.7B 4-bit基础权重重新初始化adapter，无warm-start。
seed20261121、Rank8、scale2、dropout0.05、AdamW lr1e-4、batch4、梯度累计4一致。
每臂一轮256微批次/64次更新；训练样本身份顺序及每批padding尺寸一致。
因此需要重新运行匹配的control，不能直接沿用按长度分批的旧clean-base分数作为严格对照。

新增表达会改变有效Token长度和监督前缀，这是输入改写本身的后果；相同更新次数不代表
相同计算量。不得据此宣称训练速度或成本收益。

每臂训练最多7200秒；每组开发预测最多1800秒；异常停止、历史保留、不自动重训。
训练完成后仅运行原Dev192与Hard Dev96，每臂288次，共576次本地生成。
两臂最终checkpoint都保留，不根据中间loss挑选最佳结果。
后台进程与临时防闲置睡眠一同结束，允许屏幕熄灭，但不能保证合盖、重启或断电后继续。

## 证据与文件

- `experiments/evidence_relation_classifier/relation_diversity.py`：仅从训练文件构造配对替换与血缘；
- `experiments/evidence_relation_classifier/run_relation_diversity.py`：冻结、训练、批次审计和开发评测；
- `tests/test_ft_relation_diversity.py`：行数/类别/家族守恒、源字段保持、正反配对与模型输入隔离；
- `outputs/relation-diversity-pair-20261120/`：plan、ancestry、两臂导出、日志、adapter与预测。

准备阶段使用本地tokenizer检查长度不超过512，训练前缀一致；计划冻结代码、数据、基础权重、
环境及共同批次。训练后核对实际Journal的批次身份与冻结schedule，防止只验证静态计划。

## 状态与判断边界

数据调整`Implemented`，约束测试通过；效果仍为`In Progress`，尚不能称为修复成功。
专项命令`pytest -q tests/test_ft_relation_diversity.py tests/test_ft_boundary_probe.py
tests/test_ft_clean_candidate.py tests/test_ft_training_ablation.py tests/test_ft_credibility_audit.py
tests/test_ft_run_record.py tests/test_evidence_relation_classifier_experiment.py`为27 passed；
实验代码Ruff与git diff --check通过。后台已启动，实际状态看batch.jsonl，结果完成需同时存在
batch.jsonl.run/completed.json及report.json。未重跑此前环境阻断的全量数据库回归。
本轮是一个配对种子的开发实验，不是三独立种子，也不是独立测试。
原Dev/Hard Dev已参与诊断，即使提升也只能报告开发效果；本轮没有新独立语言留出集，
未来泛化验证仍需要新增未参与调试的表达与独立复核，不能把本次模板衍生样本称为未见业务。

门槛不变：关键Recall至少0.85、结构合法率至少0.99、同输入基线与多种子稳定性通过后，
才考虑冻结模型测试。PP-FT-T、PP-FT-I与PP-H2均不运行，不调整审批/写入规则。
没有付费API调用，不执行Git写操作。
