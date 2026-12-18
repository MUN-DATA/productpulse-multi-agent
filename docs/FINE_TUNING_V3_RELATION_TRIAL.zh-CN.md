# 原45条与45+24条关系数据干预

2026-11-23，In Progress。用户授权继续一次预先约定的训练对照。
输入与失败依据见FINE_TUNING_V3_RELATION_BASELINE.zh-CN.md。

## 假设与固定条件

假设：加入同词汇关系翻转与句序配对，能够改善关系绑定，同时回放旧数据保留未知状态能力。
假设尚未证实；若失败，不自动增加epoch、改Prompt、换seed或重训。

control：原45条语义训练；augmented：原45条+新24条，69条。
两组fresh-base Qwen3-1.7B 4-bit LoRA、seed20261120、rank8/scale2/dropout0.05、
lr1e-4、batch3、180次更新、mask_prompt相同，save_every30，最终180步评估。
不续训已有adapter，不以最优checkpoint或测试成绩选择权重。

各540个样本槽位；control约12遍，augmented为7完整遍+57个槽位。
采用已安装MLX原生按长度分批、打乱批次，无额外类别/家族过采样；augmented旧:新池比例45:24。
最后不足一遍时实际旧/新曝光随批次打乱变化，不声称严格固定每类总次数。
各池类别平衡；不是相同token/FLOPs、相同epoch或相同旧样本曝光，不能作纯关系语义干预的唯一归因。
报告可以说相同更新预算下的数据集干预；不能忽略混合比例和长度分组带来的差异。

## 标签、模板与隔离

新数据仅使用runtime/train与golden/train构造监督，new_dev12不进入训练导出。
旧开发21同样不进入训练，旧原始数据/Prompt/模型/历史评估不变。
valid复制train只监测拟合，不是真正开发验证，不用于挑checkpoint。
两组训练模板前缀匹配、标签位于监督区间；最长control377、augmented381token，均<=512。
独立目录导出冻结哈希；模型推理读取runtime102条，无Golden字段。
评估阶段再读取隔离的Golden。v3首次测试36条、PP-H2、旧PP-FT-T/I均不运行。

## 执行和验收

顺序：control训练→102回放→augmented训练→102回放→统一评分。
102回放=旧训练45+新拟训练24+旧开发21+新开发12；control的新24属于未训练的开发探针。
总204次本地生成，不是204个独立案例。每组训练上限3600秒、推理900秒。
中间权重每30步保存，但必须训练正常退出且第180步与最终权重哈希一致才评分。
任一工程错误立即留痕停止；质量好坏都保留两个完整分支，无自动重试或上线。

预先冻结数据干预门槛：

- augmented旧开发正确数及每类Recall均不低于本轮control；旧21与新12输出全部合法。
- 新开发>=10/12，且严格优于control。
- 新开发正反配对>=3/4且严格优于control；两句序都正确>=5/6且严格优于control。
- 新开发insufficient必须4/4。

门槛通过也只支持单种子开发实验收益；不自动进入留出测试、业务默认路径或生产环境。
原始输出保存，不通过时分析具体旧/新能力得失，不能只挑总分。

## 入口与证据

入口：experiments/evidence_relation_classifier/v3_relation_trial.py。
新目录：outputs/v3-relation-trial-20261123，plan.json、两组data/config/adapter/train.log/calls.jsonl、
batch.jsonl及最终report.json。已启动，不重复执行prepare或run。

```sh
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 caffeinate -i .venv-ft/bin/python -u -m experiments.evidence_relation_classifier.v3_relation_trial run
```

本轮104项相关测试通过，Ruff与git diff --check通过，含配置仅数据/输出不同、分区隔离、
超时阻止后续推理和第二分支、残缺权重拒绝（复用已有测试）。没有新质量成绩。
无付费API、Git提交/推送或部署。当前仍需等待训练与最终评估。

理解检查：相同步数为何不等于相同计算量？复制训练集的valid为何不能叫开发成绩？
为何新集提高但旧类Recall下降仍须拒绝？


## 已完成结果补记（2026-11-24回查）

原批次已完成，不再In Progress：control旧21/21新9/12，augmented旧20/21新10/12，
关系配对1/4→2/4、句序两种都正确4/6→5/6，门禁false。原报告和权重未改。
后续已有权重轨迹检查见FINE_TUNING_CHECKPOINT_TRAJECTORY.zh-CN.md，亦未找到达标候选。
