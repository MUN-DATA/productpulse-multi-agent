# 冻结均衡adapter的提示词边界对照

2026-11-24。目标为定位剩余模型语义错误，不新增规则覆盖预测、不改历史成绩。

原提示词含“Treat supplied records as authentic.”，与显式unauthenticated imitation的来源案例
存在解释冲突；这只是候选原因，必须通过对照验证。另一错误是明示互斥分支未正确排除。

固定均衡180步adapter、基座、33条开发输入、温度0、64输出token、thinking关闭。
三组：source仅替换默认真实性句为尊重明示认证/权威优先关系；exclusive仅追加明示互斥规则；
both同时应用。没有实体名称、开发答案或示例复制进Prompt，不改变用户消息。
基线复用刚完成的同adapter旧20/21、新11/12，明确不是本轮重复运行。
99次本地生成，父进程600秒超时；所有原始结果保留，之后才评分。
不重新训练，不读取旧独立测试内容，不在业务层覆盖模型答案。
即使改善，也只能归为同权重提示词调整，不能称新的LoRA训练收益。

输入、代码、基座、adapter、生成messages与评分真值冻结；首次导入排序lint修正发生于
推理前，旧plan-before-import-sort.json保留。本轮开发门槛保持旧21/21、新>=11/12、
关系>=3/4、句序>=5/6、insufficient4/4且全部格式合法。不自动晋级或根据失败反复试Prompt。
代码：experiments/evidence_relation_classifier/v3_prompt_boundary.py。
目录：experiments/evidence_relation_classifier/outputs/v3-prompt-boundary-20261124。

测试104 passed，新增系统消息单因素隔离与无答案示例检查；无付费API。

## 首次完成结果

99次生成完成，全部三组未通过开发门槛。source旧20/21新11/12；exclusive旧20/21新10/12；
both旧20/21新10/12。旧基线20/21新11/12没有被同时超越，所有改动拒绝晋级。

分数相同不等于没有作用：source修好F06-P1可信来源题，却把F05-P5例外适用题从supported改错为refuted；
旧互斥分支错误保持。exclusive修好旧F09-P2互斥分支，却将旧F13-P3不足改错为refuted，
并同样伤害F05-P5；来源题仍错。both同时包含两种澄清，却未保留两种局部修复，显示交互影响。
逐题变化保存在error-diff.json，不能只宣传目标题修复或总分不变。

结论：提示词边界能够改变错误位置，但这三种固定改法均没有稳定净收益，未修改默认Prompt，
未重训或发布新adapter。不能唯一归因权重容量、遗忘或数据不足，但不支持仅补通用指令即可解决。
后续应转向训练侧关系绑定最小对照覆盖审查，特别是互斥实体、例外适用和来源优先三者，
保留未知条件控制；不复制这几道开发题训练，不继续在当前33条上搜索Prompt。
当前微调泛化阻断仍未解决。
