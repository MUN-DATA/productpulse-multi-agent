# 关系翻转开发数据补充

2026-11-23。Implemented；结构、标签隔离及配对检查Verified。
本轮仅补开发数据，未训练、未推理、未改历史评估。

## 为什么补这些数据

固定权重诊断显示LoRA在优先级翻转后未翻转预测，对干净权威反证也误判。
本批让相同词汇出现在相反关系中，检查模型是否使用关系，而非仅记住状态词。
它针对已知错误设计，不是独立留出集；未知状态与正向控制同时保留。

## 内容与分区

六家族，每家族supported/refuted/insufficient各一个基础案例，再各做一次句序翻转：
36条输入实际来自18条基础关系案例。每个正反/不足与句序变体必须作为同一家族处理。

- 拟训练：派送指令与预订偏好优先级、检验证书替代、物流类别互斥、迁移预览与持久化写入。
  四家族24条，每类8条。
- 开发验证：例外规则适用性、来源认证。两家族12条，每类4条。

优先级与凭证替代的正反例在忽略标点后具有相同词袋，只交换关系方向；
改变关系会改变正确标签，不能作为语义等价改写。句序变体只重排完整句子，标签不变。
每个家族另有未知规则/缺记录控制；不能强迫所有出现冲突的样本都输出反驳。
例外适用与来源认证引入不同关系形式，仍共享一般逻辑技能，不声称语义独立。

原45条语义训练样本ID与训练导出哈希已固定为rehearsal来源，包含15条insufficient。
它们尚未与新24条混合或启动训练；若下一步训练，必须显式记录采样权重、步数、
原有开发回归和新家族回归，避免只改善新关系而丢失未知状态能力。
当前数据不足以保证泛化，更不能因为总数增加就声称质量提高。

## 隔离与溯源

入口：experiments/evidence_relation_classifier/v3_relation_data.py。
资产：experiments/evidence_relation_classifier/v3_relation_development/。
runtime/train.jsonl、runtime/dev.jsonl仅含原始命题、证据、scope、window、合成标记与ID；
模型消息不包含ID、标签、pair_key、order或复核说明。
Golden单独记录标签、家族、句序和配对键。样本ID与标签位置经过固定随机打乱。
Manifest记录文件哈希、统计、旧训练回放来源及最近相似案例。

与原90条开发资产、36条已使用的测试记录、12条诊断探针比较：
无ID或规范化全文完全重复，最高文本相似度0.4267。
相似度不是语义去重证明；该批明确继承已知失败模式，不冒充全新独立研究问题。
旧PP-H2、PP-FT-T/I、v3首次测试及原始输出均未修改。
标注为同作者Codex辅助非盲复核，没有独立人工复核者。

## 验证与下一步

```sh
.venv/bin/pytest tests/test_statement_review.py tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check experiments/evidence_relation_classifier/v3_relation_data.py tests/test_ft_v3_relation_data.py
git diff --check
```

100项相关测试通过；Ruff/diff与数据哈希检查通过。
新增检查包括类别平衡、家族隔离、句序变体相同词汇、关系翻转相同词袋但标签相反、标签不进入消息。
一次初始测试将标点当作词的一部分而误报词袋不同，改成字母token比较后通过；未修改案例来迎合测试。

下一最小任务：先在这批开发数据上运行固定权重的基座与LoRA对照，
分别报告关系翻转是否跟随、句序一致性、insufficient召回和每家族错误。
明确支持数据干预假设后才考虑一次匹配训练；本轮没有启动后台任务。
生产/默认API接入、模型泛化修复、独立新测试均尚未完成。

理解检查：36条为什么不等于36个独立场景？为什么句序变体要留在同一分区？
为什么正反例使用相同词汇更能检验关系判断？
