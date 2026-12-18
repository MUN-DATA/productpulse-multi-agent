# 训练链路审计与单因素开发实验（2026-11-20）

## 范围与约束

本轮检查训练/推理链路、数据捷径、回放覆盖，并执行一个预先声明的输入消融。
不修改历史数据、不重新训练、不调用付费 API，不执行 Git 写操作。
PP-FT-T/PP-FT-I 的模型评估继续受开发门槛约束；PP-H2 不进入本实验。

审计的目的不是保证模型通过，而是区分代码处理错误、数据提示依赖与尚未解释的分类错误。
“删除 limitations 后变差”只能证明对该输入字段敏感；训练分布改变也可能造成下降，
不能单凭消融证明模型完全不理解语义。

## 已完成的链路检查

- 当前五份训练导出的 train/valid 共 4,224 条记录：最大 469 Token，512 长度下无截断，
  无完整标签丢失，训练前缀和完整序列一致。
- 关闭 thinking 时预填的空思考段是完整训练序列的精确前缀；这不是发现了模板错位。
- 当前安装的 MLX trainer 通过 offset 屏蔽 prompt，移位后的 target 从对应位置计入损失。
  检查针对当前导出与 tokenizer，不追认缺乏完整冻结元数据的历史训练。
- 正式评估入口统一为 `productpulse_ft.predict_mlx`：配置、环境、代码、权重、输入哈希、
  每条原始输出、完成标志可追溯。旧 PyTorch 入口仅供开发，不能承担正式评测。
- 两入口均在加载模型/读取冻结切分前阻断 test/integration。开发门槛尚未通过，不能
  为了执行测试而删除阻断；未来须增补候选冻结与三训练种子验证后再开放。
- 实际终止子进程验证：已 fsync 的预测保留，没有 completed 标记，不允许同路径覆盖。
  这是应用进程中断验证，不是断电恢复或文件系统持久性保证。

## 数据审计

历史回放采用文件顺序每类取 64 条，共 256 条，四类平衡，但仅覆盖 64 个训练家族中的
22 个，覆盖 6 个功能域。42 个训练家族没有进入这份回放。不能称为家族均衡回放。

D4/D5 的 256 条增强样本追溯到 D2 的训练来源；独立 sidecar 保留来源 sample_id/family_id，
并逐条验证继承的 hypothesis 与 scope。它们是训练家族的改写，不是 64 个新增独立家族。
没有重写旧样本或旧 Manifest。

原 Train 与 Dev 的 12 种 limitations 文本分别只对应一个标签，存在标签提示风险；
Hard Train/Dev 则使用跨类别共用的 limitations 文本。统计见
`experiments/evidence_relation_classifier/audits/20261120/data-audit.json`。

## 预先声明的实验

固定 1.7B v2 checkpoint（依据此前原 Dev 最佳成绩选择，不依据此次消融结果），
默认 Prompt、argmax、max_new_tokens=32，不加 Few-shot。
两个分支只改变 `evidence.limitations` 字段的存在与否。

原 Dev 192 条 + Hard Dev 96 条，每条各运行 keep/remove，共 **576 次本地生成**。
它们是 288 个开发 Pair 的成对运行，不是 576 个独立案例，也不是三随机种子实验。
运行顺序固定，不把单次顺序实验的延迟差当作性能优化证据。

预注册文件：`experiments/evidence_relation_classifier/limitations_ablation_plan.json`。
汇总器会验证四个 Journal 的权重、代码、环境、解码配置一致，检查输入/输出哈希与完整分母，
然后输出类别 Recall/F1、家族准确率与逐样本翻转。

## 复现入口

```bash
.venv-ft/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.audit_tokens
.venv/bin/python -m experiments.evidence_relation_classifier.audit_development --output <新审计路径>
MLX_MPI_LIBNAME=/tmp/productpulse-no-mpi.dylib HF_HUB_OFFLINE=1 \
  .venv-ft/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.predict_mlx \
  --model .model-cache/qwen3-1.7b-mlx-4bit \
  --adapter experiments/evidence_relation_classifier/adapters/mlx-1.7b-v2-seed-20261117-epoch1 \
  --split dev --limitations-profile keep --output <新预测路径>
.venv/bin/pytest -q tests/test_ft_run_record.py tests/test_ft_credibility_audit.py \
  tests/test_evidence_relation_classifier_experiment.py
```

第二个 split 使用 `hard_dev`，第二个输入分支使用 `remove`。所有输出路径必须全新。
正式报告不得只保留有利分支，也不能把这次开发复验称为独立测试。

## 实测结果与决定

四组全部完成，Manifest 比较确认权重、代码、环境和解码配置一致，输入/输出哈希完整。

- 原 Dev：keep Macro-F1 **0.9844735**，remove **0.8503485**，28/192 个标签翻转。
  两分支 contradict/scope_gap Recall 均为 1.0；support 从 0.9792 降至 0.8125，
  irrelevant 从 0.9583 降至 0.5833。
- Hard Dev：keep Macro-F1 **0.7488657**，remove **0.6861349**，7/96 个标签翻转。
  两分支 contradict Recall 均为 **0.50**，scope_gap 均为 1.0。
- 四组 JSON 合法率均为 1.0。逐类指标、延迟和逐样本翻转保存在
  `experiments/evidence_relation_classifier/audits/20261120/ablation-report.json`。
- 独立数据诊断：只从训练集建立 limitations 文本查表规则，在 Dev 上达到 **192/192**。
  这是数据捷径可用性的证据，不是模型只使用该捷径的证明。
- 实际 adapter 检查：392/392 个 LoRA 张量与文件逐值一致，无缺失或错配，196 个 B 张量非零。
  同一开发输入加载前后最大 logit 差为 21.75，证明此次加载实际生效，不证明预测正确。

**决定：第一至第三项完成；第四项仍为 Deferred，不能宣称全部阶段完成。**
困难集关键 Recall 未通过 0.85 门槛，且尚无三个独立训练种子，不启动 PP-FT-T 或 PP-FT-I。
两阶段分类仍只是候选，没有本轮证据支持直接改成两阶段。

本轮不追加 epoch。值得开展的后续训练假设是“在训练和推理中统一去除标签提示字段，
是否降低输入捷径依赖”；若开展，需固定基础模型、训练起点、样本、顺序、超参数和种子，
只改变字段处理，两个候选在相同无提示开发输入上比较。家族均衡回放应作为另一个单独因素，
不能同时修改后把收益归因于去提示。新训练开始前冻结实验方案，不能根据 PP-FT-T 调参。
本轮没有证据证明重训必然成功，也没有把删除字段后的分数当作修复后独立成绩。

## 验证与限制

- 微调专项自动化 **19 passed**，覆盖单因素输入、来源追溯、冻结测试阻断、真实子进程终止、
  Journal 不覆盖、重复/未知 ID 与缺失分母；实验目录及相关测试 Ruff、`git diff --check` 通过。
- 全量回归尝试 **158 passed / 112 failed**：先因沙箱限制无法连接 PostgreSQL，提升本机连接权限后
  发现 `127.0.0.1:5432` 拒绝连接；另有 PP-H2 冻结执行依赖不完整引起的 preflight/dry-run 失败。
  未启动共享数据库服务，未重冻 PP-H2。不能把全量回归标为通过，也不能将所有失败归为数据库。
- 全量测试涉及已有 PP-H2 校验逻辑，但本次微调实验未使用其数据；没有正式 PP-H2 模型运行，
  没有修改冻结资产。原始全量日志在 `/tmp/productpulse-20261120-pytest.log`。
- 576 次分类生成之外，adapter 生效检查另执行两次本地前向计算；付费 API 调用为 0。
- 当前结果来自合成开发数据和单个 checkpoint，不代表生产可靠性、独立测试质量或三种子稳定性。

可如实用于简历的新增表述：

1. 为本地 QLoRA 评测建立权重/输入/环境哈希、逐条持久化预测与中断保护，验证训练标签监督区间及
   392 个 adapter 张量完整加载。
2. 完成 288 个开发 Pair、576 次本地生成的字段消融，识别标签提示捷径与回放覆盖不足，
   按关键类别 Recall 门槛阻止未达标候选进入冻结测试。

理解检查：为什么 576 次生成不是 576 个独立案例？为什么查表满分不能证明模型也只会查表？
为什么移除 limitations 后下降不能直接证明需要更大模型？三个 warm-start checkpoint 为什么不是三个独立种子？
