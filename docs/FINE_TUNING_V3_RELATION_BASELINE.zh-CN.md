# 新关系开发集的固定权重对照

2026-11-23，Verified：72次本地生成完成，0训练、0付费API。
这是已知失败驱动的新开发对照，不是独立测试成绩。

## 设置

基座与原提名seed20261120 LoRA使用同一零样本Prompt、相同36条输入、
argmax、关闭thinking、64token上限。两者各36次；全部资产在调用前冻结。
24条拟训练分区、12条开发验证分区按家族隔离；这些新增样本尚未用于任何训练。
36条来自18个基础关系案例及句序变体，不能当36个独立业务场景。

除了正确数，报告句序配对是否都正确、正反关系配对是否都正确、insufficient召回。
“一直输出同一标签”的模型可能句序一致但正反关系失败，因此两指标分开。

## 结果

- 基座：拟训练12/24，开发6/12，总18/36，合法输出35/36。
- LoRA：拟训练20/24，开发9/12，总29/36，合法输出36/36。
- insufficient：基座拟训练0/8、开发1/4；LoRA拟训练8/8、开发4/4。
- 句序配对两句都正确：基座拟训练6/12、开发2/6；LoRA拟训练9/12、开发4/6。
- 正反关系配对都正确：基座拟训练4/8、开发1/4；LoRA同为4/8、1/4。

LoRA提高总分，但这批正反配对通过数未增加；不能用29/36掩盖关系翻转缺口。

LoRA七条错误全部保留：

1. 派送优先级：反向句序的supported误判refuted；正向句序正反配对正确。
2. 证书替代：反向句序的supported误判refuted；正向句序正反配对正确。
3. 实际写入：明确仅预览、没有写入的refuted，两句序均误判insufficient。
4. 例外规则适用：正向句序的supported误判refuted；反向句序配对正确。
5. 来源认证：supported在两句序均误判refuted，未稳定使用哪一响应经过认证。

这进一步支持关系绑定与句序迁移不稳，而非“所有未知状态都不会”或“需要更多相同轮次”。
一条短dry-run冒烟正确不代表其他无写入表达也正确，历史失败仍有效。
结果不证明某个超参数是唯一原因，也不证明扩充这24条后必然改善开发分区。

## 下一步训练设计边界（尚未执行）

目前有理由考虑一次明确的数据干预：仅将新拟训练24条加入原45条语义训练回放，
保留全部原insufficient样本；新开发12条、旧开发21条和历史36条测试不得进入训练。
需要先冻结是否从基座重训、采样权重和总优化步数，并有同预算原45条训练对照，
才能将变化归因于新数据而非增加训练计算。现有首seed不能自动视为同预算对照。

验收至少包括：新开发正反配对与句序正确率改善、原开发不退化、insufficient不损失。
不得用已看过的36条测试再次报告“首次独立泛化提高”。不自动搜seed或持续加轮次。
本轮停在完成固定权重对照，无后台训练；生产接入与泛化修复仍未验证。

## 可审计文件

入口：experiments/evidence_relation_classifier/v3_relation_baseline.py。
输出：outputs/v3-relation-baseline-20261123/plan.json、calls.jsonl、report.json及完成哈希。
评分器在生成完成后读取Golden；模型仅接收runtime字段。
72条开始/结束对应，144条账本事件与输出哈希核验通过。

验证：

```sh
.venv/bin/pytest tests/test_statement_review.py tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check experiments/evidence_relation_classifier/v3_relation_baseline.py tests/test_ft_v3_relation_baseline.py
git diff --check
```

102项相关测试通过，Ruff/diff通过。新增测试确认常量输出不能通过关系配对评分，
并检查理想标签的指标、重复ID拒绝。无数据库或默认API变更。

理解检查：为何29/36不代表关系翻转已改善？为何要保留原45条回放？
为何数据干预需要同训练预算的对照？
