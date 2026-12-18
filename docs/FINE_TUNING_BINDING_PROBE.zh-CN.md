# 新关系表达的基座与LoRA对照

2026-11-26。Completed experiment；局部开发观察已验证，泛化验收未通过。

## 协议

新增PP-BD-F01—03三个家族，互斥实体分配、当前权威来源、例外成员关系。
每家族三类各一个基础命题场景，每场景两种句序：9个基础场景、18条输入，不是18个独立家族。
与已有102条训练/开发输入无ID或规范化文本完全重复；没有全历史近似去重，不能证明语义独立。
同作者合成、非盲标注，明确为失败导向开发诊断。例外规则同时声明必要与充分条件，避免only歧义。

固定原始Prompt，同基座、同输入、argmax、thinking关闭、最多64输出token。
对比未微调基座与已完成均衡180步adapter，共36次本地生成。没有规则后处理、提示词修改或重训。
runtime/truth分离，worker只读runtime；模型/adapter/代码/输入/messages哈希在运行前冻结。
父进程600秒硬超时；原始输出、逐次started/finished及完成哈希保存，失败不覆盖。
目录：experiments/evidence_relation_classifier/outputs/v3-binding-probe-20261126/。

## 结果

基座9/18；LoRA14/18。全部输出格式合法。
按家族：互斥基座4/6、LoRA6/6；权威来源均3/6；例外基座2/6、LoRA5/6。
关系正反两题均正确：基座2/6、LoRA3/6；句序两种均正确：基座4/9、LoRA6/9。
LoRA insufficient Recall6/6，supported与refuted均4/6。

LoRA错误：
- F02-P1-forward：支持→反驳；F02-P1-reverse：支持→不足。
- F02-P2-reverse：反驳→不足。
- F03-P2-reverse：反驳→支持。

来源家族占4个错误输入中的3个（两个基础场景），仍存在句序敏感；互斥在此表述下可正确。
这支持优先审查来源-内容关联训练覆盖，不证明互斥能力已普遍修复，也不证明数据是唯一根因。
没有选择性隐藏未知条件：6个不足控制均正确，但明确关系仍存在过度弃答。

本轮只能报告“冻结adapter在新开发表达上比同Prompt基座多答对5条”，不能写独立测试准确率、
生产效果或微调最终验收通过。该批已参与诊断，后续只能作为开发回归，禁止当未见测试重包装。
下一步候选为新增训练家族中的来源与内容交叉绑定、权威方向翻转和句序对照；
不复制这些开发题，不平均堆场景数量，保留旧33条和本18条为开发回归。

## 验证

105项微调相关测试通过，包含配对词汇相同、三类平衡、ID/标签不入消息；Ruff/diff通过。

```sh
.venv/bin/python -m pytest tests/test_ft*.py tests/test_claim_fact_boundary.py tests/test_evidence_relation_classifier_experiment.py
.venv/bin/ruff check experiments/evidence_relation_classifier/v3_binding_probe.py tests/test_ft_binding_probe.py
```

本轮0训练、0付费API、未修改旧评测资产、未提交Git。当前没有后台训练。
