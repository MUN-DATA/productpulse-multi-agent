# 回到微调泛化阻断：checkpoint轨迹诊断

2026-11-24。用户明确要求解决模型泛化，而非以规则/API成果替代。
本轮停止扩充认证设施和业务接口。规则组合12/12不作为模型改进证据。

## 回看确认

v3首次36条测试三seed为31/31/29，第三seed关键类别不达门槛；历史成绩只读保留。
新关系干预control旧开发21/21、新开发9/12；augmented旧20/21、新10/12，门禁失败。
错误集中于来源选择与未知完整性，但“关系表达不稳”只是行为定位，不足以唯一归因。
此前valid复制train仅检查拟合，固定最终180步，没有用已有中间权重检查开发误差轨迹。
因此“是否训练后期发生退化，是否存在更好的中间候选”尚未被验证。

## 本轮单一假设与判定

检查既有augmented的30/60/90/120/150/180步，同33条开发输入（旧21、新12），共198次生成。
不训练、不改变数据、Prompt、模型、解码；不运行旧36测试、PP-H2或PP-FT-T/I。
每个checkpoint单独从基座加载，避免adapter叠加；临时副本独立目录，不修改旧权重。
固定温度0、max_tokens64、thinking关闭；父进程900秒硬上限，caffeinate随父进程结束。
原始输出与started/finished记录持久化；评分验证完整标记和所有调用身份，无缺失选择性计分。

新的开发候选条件（不是降低历史门槛）：旧21/21保持；新至少11/12；关系正反至少3/4；
句序两种均正确至少5/6；新insufficient必须4/4；33条全部格式合法。
取最早达标checkpoint；没有则明确候选为空，不选总分最高硬宣布通过。
比较第180步重放与已有输出，记录不一致，排除把运行漂移当训练轨迹。

数据属于已经参与开发的案例，checkpoint选择会进一步使用它们，不能声称独立泛化提升。
即使达标，也仅成为开发候选；需要新训练seed稳定性与未使用的新测试才能宣称解决阻断。
本轮最多198次本地推理，0API费用，不增加训练轮次。

入口：experiments/evidence_relation_classifier/v3_checkpoint_audit.py。
资产：outputs/v3-checkpoint-audit-20261124/。
冻结runtime/truth/Prompt相关代码/权重/基座哈希；truth只在评分读取内容。
运行前仅做lambda改def的lint修正，原plan-before-lint-fix.json保留，再冻结新代码哈希，尚无推理。
工程异常保留并停止，不自动重训或修改门槛。

## 完成结果

198/198本地生成完成，所有原始输出和完成哈希保存；没有新增训练或付费。
按30/60/90/120/150/180步，旧开发正确数依次13、17、21、13、18、20（分母21），
新开发依次8、8、8、7、10、10（分母12）；关系正反配对依次0、0、0、0、2、2（分母4）。
所有checkpoint门禁均失败，candidate_step=null。180步33条与原输出标签完全一致。
这排除了“已有保存的中间checkpoint能直接通过当前门槛”，不排除未保存步数或其他训练策略，
但不继续逐步搜索幸运checkpoint。轨迹不是单调先好后坏，不能将结果简单归因于过拟合。

**以下批次推断已被后续实际CacheDataset核查推翻，保留用于审计，不再作为训练决策依据。**

进一步读取本机MLX trainer实现：先按token长度固定组成batch，再随机打乱batch顺序。
对实际69条训练文本重建23个batch，每个batch3条：纯单类batch为0，包含全三类batch也为0，
全部仅包含两类。类别总量平衡不等于每个梯度更新平衡；但没有证据证明这是唯一根因。
该重建没有复现训练RNG顺序，不能声称知道每一步实际使用的样本。
完整记录batch-composition-audit.json，不修改安装库或既有训练。

下一项可检验的模型实验应限定为“固定69条/模型/Prompt/180更新/学习率，只改变训练批次构成”，
比较原长度分组与每批三类各一条；原数据所有类别均23条，不需要复制开发样本。
必须先实现并测试采样与曝光账本，确认数据无丢失、每epoch全覆盖、训练/开发隔离，
且承认padding/token成本可能变化。此处仅形成有证据的新假设，未启动该实验。
若失败，保留结果，不降低门槛，不把规则或接口成绩代替模型结果。

测试：96项微调相关自动化通过，新增checkpoint门槛/分区检查；Ruff与diff检查通过。
当前模型泛化阻断仍未解决。既有开发有效的局部收益可报告，独立测试成功不可报告。


## 分批统计更正与修复（2026-11-24）

前一轮离线重建使用了token长度，而实际CacheDataset.itemlen()调用len(self._data[idx])；
当前ChatDataset返回只有messages键的字典，69条长度均为1。因此原生稳定排序保持输入顺序，
只打乱固定batch的顺序。真实原23批中17批包含三类、6批只有两类，纯单类0批。
此前“23批全部只有两类”错误，不能用于证明根因。原错误artifact保留，正确报告在
outputs/balanced-batch-validation-20261124/report.json。

已新增balanced_batches.py：每个epoch独立打乱三类索引池，再每类取一条构成batch3，
打乱批内和批间顺序。要求三类均非空、数量相等，不复制或丢弃样本；局部随机数生成器
避免修改全局随机状态。仅用于训练，验证保留原生迭代器；不改已安装MLX库。
数据集顺序必须与训练导出逐条一致，分布式/非batch3/监督截断直接拒绝。
当前以实际MLX接口为契约，依赖CacheDataset._data私有结构，依赖更新时必须重验。

balanced_lora.py为显式入口，通过train(iterate_batches=...)注入，结束恢复函数和argv。
拒绝已有adapter输出与续训配置，避免覆盖原实验。逐批保存epoch、indices、label、
记录hash、token长度、监督offset与padding宽度。标签仅用于采样，不增加到推理输入。
日志代表batch已yield，不是该步优化器已完成；训练正常退出与最终权重仍须单独核验。

真实MLX ChatDataset+CacheDataset+tokenizer+张量dry run（未加载模型/未优化）：
180批、540样本槽位，三类各180；7完整epoch各69条恰好一次，第8轮19批。
输入与监督offset保留，无截断，完整日志哈希已保存。此结果是采样正确性验证，不是训练效果。

测试命令：

```sh
.venv/bin/python -m pytest tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check experiments/evidence_relation_classifier/balanced_batches.py experiments/evidence_relation_classifier/balanced_lora.py tests/test_ft_balanced_batches.py
```

101 passed，含5项新采样/训练入口测试；Ruff/diff通过。
修复状态：分批约束Implemented且采样Verified；真实训练与泛化收益Planned。
下一步可做一次单因素有界训练对照，但由于原17/23批已经平衡，预期改善需谨慎，不能承诺成功。
保持原69条数据/模型/Prompt/180更新等不变，明确新分批也改变样本顺序与padding，
不是纯“类均衡”因果归因。不得以采样成功宣布泛化阻断解决。
