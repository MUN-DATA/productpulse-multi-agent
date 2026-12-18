# 固定权重的关系敏感性诊断

2026-11-23。Verified：24次本地生成、0训练、0付费API。
这是首次测试后的开发诊断，不是新的独立测试，不修改历史成绩。

## 方法

12个探针，固定原始基座与提名LoRA，使用同一零样本Prompt、输入、argmax、
关闭thinking、64token输出上限，每方案12次。每家族claim/scope/window保持相同，
只更改evidence。不是所有变体都语义等价：正反例改变事实/规则，预期标签随之变化；
旧记录变体添加干扰，预期标签不变。每组均有supported/refuted/insufficient控制。
未提供Few-shot示例，因而能排除上轮基线与LoRA示例上下文不同的混杂。
全部Prompt/代码/模型/adapter/环境在调用前冻结，逐调用原始输出和完成哈希保留。

## 结果和可支持的结论

两个方案均8/12，错误集合不同；小型定向样本不适合宣称总体能力高低。

提交组：明确否定、明确提交、简短dry-run，两模型均正确。
提交结果未知时基座错误refuted，LoRA正确insufficient。
这否定了“LoRA完全不懂否定或dry-run”的解释；不能证明历史较长dry-run表达已修复，
因为该表达与本轮不是严格单因素等义对照。

优先级组：只交换优先规则，正确答案应refuted→supported。
基座在这一配对中能正确翻转；LoRA两次均supported，未正确使用优先规则。
优先级未知时基座错refuted、LoRA正确insufficient。
仅重排租户优先的句序，基座由正确refuted变成错误supported；LoRA原本与重排均错误supported。
说明基座也有句序敏感，不应把更换模型当成无条件修复。

权威状态组：干净输入“当前active，排除suspended”，应refuted。
基座正确，LoRA错误supported。添加旧的suspended记录后，基座变错supported，
LoRA变成错误insufficient。单独去除旧记录不能修复LoRA，该失败不只由旧记录干扰造成。
真正的同等权威冲突时，两者均正确insufficient；当前suspended的正向控制也都正确。

本轮有两个同输入基座正确而LoRA错误的条件：租户优先、干净权威反证。
这支持该adapter在这些输入上的关系判断退化，不足以唯一归因学习率、rank、训练轮数或
泛称“灾难性遗忘”。本轮只评提名seed，其他seed是否存在同样变体表现未测。
没有校准置信度，不能用投票/自报置信分数把这些错误自动放行。

## 决策

停止无假设的增epoch、搜seed、改测试标签。当前模型保持显式离线审阅用途，所有预测需核对。
本轮没有修改审批、安全规则、默认API或生产链路，也没有新训练。

如继续训练，先定义可反驳假设：现有数据主要学到状态词匹配与“冲突→未知”，
缺少足够的角色绑定/关系翻转对照。该假设目前尚未证明。
最小开发干预应在新业务对象中构造相同词汇、不同关系的配对：
交换谁覆盖谁、谁排除谁、哪个来源当前有效；同时保留未知状态与正向控制，
避免再次损失insufficient收益。先检查配对标签与原有开发回归，再讨论一次匹配训练。
不能把上述12个探针直接加入训练后用原成绩宣称泛化。

## 文件与验证

- 入口：experiments/evidence_relation_classifier/v3_sensitivity.py。
- 原始证据：outputs/v3-sensitivity-20261123/plan.json、calls.jsonl、report.json及完成标记。
- 新测试：tests/test_ft_v3_sensitivity.py，校验固定命题、正反/不足控制、标签不入Prompt。
- 98项相关测试通过；新增脚本/测试Ruff通过，git diff --check通过。
- 完成标记48条开始/结束事件、24条生成，输出哈希一致。

理解检查：交换优先级后标签不翻转说明什么？为何相同总分仍可能发生能力退化？
为何基座在干净反证上答对不代表它可替代整个分类器？
