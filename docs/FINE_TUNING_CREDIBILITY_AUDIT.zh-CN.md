# 微调可信度核查（2026-11-19）

> 2026-11-20 后续进展见 [链路检查与成对消融](FINE_TUNING_AUDIT_EXPERIMENT.zh-CN.md)：
> token/adapter/血缘核查与 576 次开发生成已完成；关键门槛仍失败，冻结测试保持 Deferred。
> 本文下方“尚未执行”描述保留为该批次的历史记录。

结论：暂停新增训练与正式测试。历史分数保留为开发观察，尚不能证明容量不足、两阶段方案更优或系统收益。先补输入与实验血缘，再设计单变量实验。

## 已核实的链路

检查当前安装的 `mlx_lm/tuner/datasets.py`、`trainer.py`、`lora.py`、`generate.py` 以及项目导出/预测代码。

- `ChatDataset.process` 的训练前缀未显式设置 `enable_thinking=False`；推理显式设置。CPU tokenizer 检查全部现存 mlx-data*/train、valid 共 4,224 条记录，前缀均不同。
- 差异不是标签丢失：完整训练序列包含空 `<think>\n\n</think>` 后接 JSON；推理预填该空思考段。这是监督范围与预填策略不同，不能单凭前缀差异认定功能缺陷。
- 上述记录均不超过 512 token，最大 469；所有完整 JSON 标签都在监督区间。该结论针对当前本地 1.7B tokenizer 与现存导出，不代替历史训练快照验证。
- 本地 MLX 默认 sampler 为 argmax，项目预测未传自定义 sampler，因此确定性解码说法有代码依据。
- `utils.load` 在传入 adapter_path 时加载 adapter；尚未通过历史文件哈希证明每个结果对应的准确权重版本。
- `lora.py` 加载续训权重后重新创建 optimizer。跨进程追加训练不能描述成恢复了优化器状态的连续 epoch；随机顺序也不能假定连续。

复现命令：`HF_HUB_OFFLINE=1 .venv-ft/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.audit_tokens`。
只读取本地 tokenizer 及训练/开发导出，不读取 PP-FT-T、PP-FT-I 或 PP-H2 内容，无模型推理。

## 数据与统计风险

- `schema.model_input` 传入 `limitations`。原生成器按标签写入诸如 `platform does not match the target scope`、`different feature and outcome`。这是答案相关的人工提示/捷径风险；不是直接传入 label 字段，但高分不能单独证明从原始证据推理的能力。需要在训练侧做去除该字段的消融。
- 原训练集的类别平衡不等于多样性充分。D4/D5 从 D2 的训练侧家族复制再改 ID、措辞；这些是同源增强，不能额外算作独立业务家族。
- `_balanced_replay` 按文件顺序取每类前 64 条；它保证类别平衡，未保证覆盖全部领域/家族。需报告实际来源分布。
- 开发集用于调参符合其职责。反复使用会增加对开发集的过拟合风险，但不能说使用开发集调参本身是泄漏；PP-FT-T 的独立性另行判断。
- 0.7917 分别对应原 Dev 的 38/48 和 hard-dev 的 19/24。样本共享模板和家族，不能把每个 Pair 当成完全独立观测计算可信区间。
- “错误集中于负面词”“容量不足”目前都是待检验假设；没有控制变量消融证明。

## 实验血缘与评分缺口

- 当前 `mlx-data/train` 系统 Prompt 长度 621，v2—v5 为 212。现存文件可能经覆盖；无法由当前文件逆推出各历史 run 的实际 Prompt。历史结果需标注此限制，不能继续笼统称为 Prompt 一致。
- `predict_mlx` 输出缺少模型/adapter/tokenizer/输入/Prompt 哈希及依赖版本，且末尾一次性写入，无已有文件保护。进程中断可能丢失中间预测，同名运行可能覆盖结果。
- `metrics.classification_report` 用字典转换 ID，会静默合并重复 ID；未显式提供合法性字段时默认 True。这些应在正式评估前改为严格输入验证。
- 协议要求至少三个独立随机种子；当前多个 warm-start 阶段不等于独立种子重复实验。缺少校准的低置信度拒绝验证；JSON 合法不代表语义可信。
- 本机延迟受不同时间负载影响；不能把前后差异直接归因于 adapter。此前对过热、内存压力的断言缺少系统遥测证据。

## 修复顺序与出口条件

1. 固化每次运行的输入、Prompt、tokenizer、依赖和 adapter 哈希，禁止覆盖，逐条落盘；评分拒绝重复/未知 ID，并显式记录缺失预测。
2. 明确空思考段的监督/预填契约，加入 token 级回归检查；不要在未证明有误时修改历史模板。
3. 保留现有数据，新增可选输入消融去除人工 limitations；记录增强样本的原家族血缘，按家族抽样回放。
4. 冻结一组训练侧单变量实验及预算，再验证具体假设；两阶段模型只作为候选，不能提前视为必然修复。
5. 血缘可追踪、评分输入严格、开发门槛满足后，才冻结候选并按协议首次执行模型 PP-FT-T 比较。

本轮核查未运行新训练、模型预测、付费 API 或 Git 写操作。历史资产与分数未重写。

## 第一批修复记录

当前实际使用的 `predict_mlx` 已接入 `run_record`：输出与 `.run` 目录独占创建，
记录本地模型（含 tokenizer）/adapter/输入/消息/代码哈希、依赖版本与配置；
每条预测 flush/fsync，完成时单独保存带输出哈希的 completed.json。
缺少完成标记的记录必须按未完成处理；不自动续跑或覆盖。崩溃仍可能留下最后一条不完整 JSON，
应保留并报告解析错误，不得静默丢弃。哈希是启动时快照，要求运行期间资产不可变。

评分器拒绝重复或非法 ID、未知预测 ID、空或非法 Golden 标签；新增缺失预测计数，
缺失预测继续进入召回分母。缺少明确 structured_output_valid=True 时不计结构合法。
历史指标文件不重写；旧规则输出若没有该字段，新的结构合法率不能沿用旧默认 True 口径。

验证：`.venv/bin/pytest -q tests/test_ft_run_record.py tests/test_evidence_relation_classifier_experiment.py`
为 14 passed；Ruff 与 git diff --check 通过。覆盖重复 ID、未知 ID、缺失分母、
已存输出保护及模拟中断后预测可读取；未执行真实进程 SIGKILL/GPU 推理。

范围限制：旧 PyTorch `predict_local` 入口尚未接入 journal，不可用于正式评估；
本批也没有补造历史哈希或修改训练数据。token 契约、limitations 消融和家族回放仍待后续处理。
