# 均衡分批单次训练与自动回放

2026-11-24，训练和回放已完成，候选门槛未通过。用户授权继续推进，目标是模型本身的泛化，不以规则组合或API代替。

## 固定条件与差异

使用既有augmented的69条训练、同一Qwen3-1.7B 4-bit基座、Prompt、seed20261120、
LoRA rank8/scale2/dropout0.05、lr1e-4、batch3、180更新、max_seq512、mask_prompt。
从基座训练，不续训adapter，不选择中间checkpoint；每30步保存仅防止工程失败全丢。
配置仅adapter输出目录改变，训练入口替换为显式balanced_lora。
比较对象为已有同69条augmented最终180步结果；旧21分之20、新12分之10，门禁失败。
这是复用历史control，不是本轮重新训练control的随机重复实验。

每个batch三类各一条；固定seed下每epoch各类池独立打乱、批内及批间打乱。
原本已有17/23批全三类，不可重复错误“原批次全不平衡”的说法。
干预同时改变样本顺序、配对、padding与最后不完整epoch曝光，不能唯一归因为类别均衡。
模型和数据总数不变，计算量/总token不承诺完全一致。
valid仍为训练副本，仅监控拟合，不作为泛化指标；另在训练完成后生成式回放真正开发分区。

## 自动流程与门禁

v3_balanced_trial prepare冻结源码、输入、评分真值、模型、环境和对照报告哈希。
run顺序执行：训练→检查180步权重与曝光账本→102次回放→评分。
102条为旧训练45+关系训练24+旧开发21+关系开发12；实际独立开发输入33条，不是102个新案例。
推理只读取runtime，评分才读取truth。旧测试36、PP-H2、PP-FT-T/I不运行。

门槛预先固定：训练至少66/69且全部格式合法；旧开发21/21；新至少11/12；
关系配对至少3/4、句序两种都正确至少5/6、新insufficient4/4，开发全部合法。
通过也只是单seed开发候选，不自动上线或宣布独立泛化成功。
失败保留全部输出，不自动改轮次/Prompt/seed；工程失败终止后续阶段。

训练最长3600秒、回放900秒，均由父进程subprocess.run硬超时控制；caffeinate -i绑定批次。
不阻止显示器熄屏，不保证合盖、系统关机或强制终止后仍运行。
逐批记录已yield的索引/类别/样本哈希，不等于已完成优化步；必须同时检查正常退出和最终权重。
只有完整180步权重与最终adapter相同才进入回放。

目录：experiments/evidence_relation_classifier/outputs/v3-balanced-trial-20261124/。
检查batch.jsonl、balanced/train.log、balanced/balanced-exposure.jsonl、balanced/calls.jsonl与report.json。
report.json和batch.jsonl.run/completed.json尚不存在时，不能宣称已完成。

## 当前验证

103项微调相关测试通过，新增配置差异与训练超时阻止回放测试；Ruff/diff通过。
首次测试因命令数组断言索引写错而失败，修正测试索引后通过，未改变训练逻辑。
启动已确认模型加载、训练器180步参数以及初始验证运行；当前无新模型成绩。
无付费API、Git提交/推送、数据库变更或新业务接口。


## 完成结果

180步训练与102次回放均完成；完成哈希、最终权重、曝光账本核验通过。训练69/69；旧开发20/21，新开发11/12（原10/12）；关系3/4（原2/4），句序5/6，insufficient4/4。全部输出合法。candidate_gate=false，因为旧开发未达到21/21。

剩余错误：PP-FT2-D-F09-P2实际唯一分支auto-accept，却把manual-review命题判supported，应refuted；PP-FT3-R-F06-P1可信Cedar报告public、不可信Maple报告private，却将public命题判refuted，应supported。旧退款账本不足案例恢复正确，但互斥分支仍出错，旧正确数相同不代表错集相同。

这是单seed开发局部改善，不是独立泛化通过。没有启动下一次训练；先定位剩余关系错误，不直接复制开发题训练。
