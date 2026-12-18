# v3 确定性事实与语义分类边界实验

2026-11-21，任务重新设计；2026-11-23复核批次完成。状态Verified（单种子合成开发实验）。旧任务/数据/失败结果不改写，独立测试与集成尚未验证。

## 问题和最小边界

v2把数值、时间、采集完整性和语义推断混在同一个小模型任务里。
本轮将可计算部分由确定性代码执行；语义分类器只负责剩余文本关系。
每条案例仍进入系统评分，不能删除被路由走的困难案例来声称模型提升。
主指标分别为确定性路径覆盖/正确率、模型语义子集表现、混合系统完整案例表现。
与旧端到端三分类不是同任务，不能直接对比总分宣称微调收益。

## 与实际工具的连接

`app/analytics/claim_facts.py`新增可选适配器，输入真实`EvidenceEnvelope`与可信结构化数值/时间，
输出保留evidence_id/source_record_ids的计算事实；不输出证据角色或审批结论。
复用已有compare_rates，不让模型算比率；不同时钟不假装有可靠先后顺序；
完整采集和最大延迟条件不足时不把事件缺失当作未发生。
`semantic_payload`不带evidence_kind、limitations或评估真值。
测试通过真实BehaviorTool的公开方法和合成只读Repository产生Envelope，再进入适配器。
这验证工具契约连接，不是生产数据库/真实数据接入；默认Runtime/API没有改动。
现有工具没有统一提供全部结构化原始时间与完整性信息，生产接入仍需明确上游字段来源。

## 合成样本兼容层与局限

`v3_boundary.py`通过有限文本语法读取既有合成案例中的事实，处理计数、目标分群比率、
顺序、双窗口阈值、唯一会话覆盖、时间比较、采集延迟。它不读取ID、Golden或标签。
这是开发数据兼容解析，不是通用生产NLU解析器；部分语法在已知开发案例基础上设计，
因此确定性规则的高分不能宣称独立泛化。生产应由工具直接提供类型化事实，不应依赖此解析器。
未覆盖的文本关系走语义路径，规则单独评分时abstain，不隐瞒未覆盖项。
确定性label只用于路由与系统结果，不注入模型Prompt。

## 数据与防泄漏

保留全部90条旧开发资产：60训练、旧开发12、新开发18。
确定性路径处理训练15/旧开发9；语义训练45（15家族）、语义开发21（7家族）。
语义三类均衡：训练每类15、开发每类7；训练/开发家族不重叠。
这些数据均已参与开发，不建立虚假的“新独立测试”身份；本轮无新的独立业务案例。
生成新的runtime路由资产、训练导出、配置、哈希；旧数据只读。
训练读取训练标签合法；模型推理只接收claim/evidence，开发Golden仅由评分器读取。
作者非盲复核、同源合成表达和少家族带来的风险继续保留。

## 固定比较与训练

相同语义Prompt、目标证据、模型、64token上限、argmax、关闭thinking、严格JSON：
基础零样本与原F01三示例各21次开发推理；LoRA训练回放45+开发21次，共108次模型调用。
规则baseline单独记录覆盖和abstain；同一确定性路径用于全部模型的混合系统，不冒充模型增益。
一次fresh-base Qwen3-1.7B 4-bit LoRA，rank8/scale2/dropout0.05、lr1e-4、seed20261120，
batch3、180更新，对45条为12epoch；valid复制train仅监控拟合，不选择checkpoint。
这是新的完整候选，不是仅改变单因素的因果实验；与旧训练batch4等差异如实披露。
训练上限1800秒，每个推理阶段600秒，异常记录并停止，不重试不搜索seed。

预先门禁：训练至少42/45正确且全部合法；语义开发每类Recall>=0.75、全部合法、
Macro-F1不低于Few-shot且正确数严格更多。未通过不进入测试/集成。
通过也只表明单seed开发候选可进一步验证，不自动宣称独立泛化或生产能力。
本轮明确只授权这一有界本地试验，无付费API。多seed、新独立测试、可选Runtime集成仍有后续门禁。

运行：`python -m experiments.evidence_relation_classifier.v3_semantic prepare` 后
`caffeinate -i python -m experiments.evidence_relation_classifier.v3_semantic run`，使用`.venv-ft`和离线环境。
完成时保存report.json、逐调用原始输出及完成哈希；本报告后续补充真实结果，不能只根据loss下结论。

## 本轮实际结果（2026-11-23复核）

固定180更新正常完成，训练可调参数8.716M，峰值内存日志8.443GB。
训练生成式回放45/45正确，45/45格式合法。完成108次本地模型生成：
零样本开发21次、Few-shot开发21次、LoRA训练45次及开发21次。
这些是90条既有资产中的45条语义训练、21条语义开发及24条确定性路由案例，
不是108个独立案例。总输入52,658 token，输出重新编码计数842 token；无付费API调用。

相同21条语义开发样本：

- 零样本：11/21，Macro-F1 0.4627，格式合法18/21。
- 同基座三示例Few-shot：14/21，Macro-F1 0.5444，格式合法21/21。
- LoRA：21/21，Macro-F1 1.0000，格式合法21/21；三类Recall均7/7。

Few-shot的7条错误均为insufficient；LoRA本次全部识别正确。
旧互斥分支案例F09-P2在语义路径中正确预测refuted；F10时间顺序家族则由确定性路径处理，
不能声称LoRA已学会它。当前开发门禁candidate_gate=true，无被隐藏的LoRA开发失败。

规则路径覆盖完整开发集9/30，覆盖项9/9正确，其余21条abstain。
规则baseline的valid字段表示有可用标签的覆盖数，不是JSON合法率。
全部模型共享相同规则后，完整30条开发成绩分别为零样本20/30、Few-shot23/30、LoRA30/30。
LoRA完整结果中的9条来自规则、21条来自模型；不能把30/30全部算作模型贡献。
旧开发12/12、新开发18/18仅为当前混合系统的开发回归结果。

21次语义开发生成耗时分别为零样本14.640秒、Few-shot29.455秒、LoRA23.130秒；
输入分别7,570、21,472、7,570 token。计时不含模型加载，不是API端到端延迟；
串行单次本机运行还受热状态影响，不能据此承诺稳定性能收益。

## 证据与复现

资产目录：`experiments/evidence_relation_classifier/outputs/v3-semantic-boundary-20261121/`。
保留plan、配置、导出数据、adapter、训练日志、全部原始输出、阶段日志和report.json。
本轮复核baselines/lora逐调用started/finished对应关系、42/66调用计数、输出完成哈希、
批次6条阶段记录及全部冻结文件哈希，均一致；未再次生成预测或重新训练。

- plan SHA256：`6b067630f0d7161c452ff16b7a04df41735e5df69ad30eb3e04e12d03aa6f84a`
- adapter SHA256：`d63104cdea53a9f15a62f80f92135a035c507bc26c4ea9ad556a6033e7cd0b8a`
- report SHA256：`68538d51a0107987991aea0d4a4df0c03ecca697af43ef0ee721666d1527b346`

验证命令：

```sh
.venv/bin/pytest tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check app/analytics/claim_facts.py experiments/evidence_relation_classifier/v3_boundary.py experiments/evidence_relation_classifier/v3_semantic.py tests/test_claim_fact_boundary.py tests/test_ft_v3_semantic.py
git diff --check
```

77项相关测试通过，Ruff和diff检查通过。未运行本轮无变更的PostgreSQL/进程故障测试，
不宣称当前全仓库、数据库集成测试全部通过。适配器同时拒绝字符串布尔值与非法延迟值，
避免把`"false"`当成可信时钟同步或完整采集标记。

## 结论、后续门禁与简历边界

本轮获得的是有基线支持的**单种子开发收益**，不是独立泛化证明。
训练和开发无家族ID交叉、模型输入无标签，但同源合成表达与反复观察开发集仍会导致过拟合。
规则兼容层也是已知开发语法，30/30不等于真实产品异常诊断准确率100%。
默认Runtime/API未接入新模型，审批与写入不变；旧PP-H2、PP-FT-T/I没有运行。
v3三分类任务与旧四分类冻结测试不一致，不应直接套用旧测试集。

下一步最小任务：保持当前候选与数据不变，补两枚独立训练种子；通过稳定性检查后，
为v3定义并冻结从未用于调参的新家族测试集，比较同一规则/Few-shot/LoRA方案。
新独立测试、校准后的拒答/回退、可选Runtime集成与端到端验证仍为Planned；
未完成这些步骤前不将该候选作为默认业务能力发布。

可如实使用的候选表述：

- 将数值、时序与采集完整性判断拆为确定性事实处理，保留证据来源，并分别评估规则覆盖、语义分类与混合流程。
- 基于Qwen3-1.7B完成4-bit LoRA窄任务实验，在21条合成语义开发样本上由同基座Few-shot的14/21提升至21/21；明确标注单种子开发结果，独立测试待完成。
- 建立冻结配置、逐调用原始输出与完成哈希核验，保留历史失败和108次本地生成记录，77项相关自动化测试通过。

理解检查：为什么9条规则结果不能算LoRA收益？为什么家族ID不重叠仍不等于独立测试？
为什么当前30/30不足以直接接入默认审批工作流？
