# 结构化辅助判断：小规模业务开发验证

2026-11-24。固定模型与规则的开发诊断，不是独立留出评估，也不是微调收益复验。

## 预先固定的比较

12条新写的英文合成案例：8条事件缺失陈述（4个存在反证、4个零记录但采集未确认），
4条规则尚不支持的提交/恢复/发送/取消陈述。答案为supported 2、refuted 6、insufficient 4。
案例由同一开发者编写并给出真值，没有独立盲审；围绕已知失败类型设计，不代表业务分布。
ID为PP-SU-D-001—012；只用于开发，不进入PP-H2/PP-FT-T或历史成绩。
未进行全历史近似去重，因此不宣称新案例与旧案例在推理结构上独立。

模型使用statement shadow相同的冻结首seed LoRA与Prompt，温度0、每条最多64输出token，
不改权重、不训练。12次实际模型生成，对同一输出同时计算原提示和组合方案，不重复运行模型。
组合方案在8条显式absence契约上使用structured_review；4条不支持的语义案例回退原提示。
单独报告结构化覆盖，不把unsupported当insufficient，也不以全部弃答冒充提升。
两种结果仍只是待人工核对的建议，不修改诊断、HITL或写入。

输入事实对称：模型看到自然语言查询计数及采集状态；规则看到相同计数和未知完整性字段。
count来自显式Mock工具观察，不是根据答案标签生成；truth.json不传给worker。
这是受控结构化输入的比较，未包括从原文自动提取字段的误差，也未验证数据库采集真实性。
正计数问题明确问“是否有存储记录”；零计数问题问“是否真实发生”，未知采集应保留不足。
这两个命题层次不同，不能将正计数的数据库证明外推为外部事件认证。
手工提供路由与字段，不计提取/查询成本，不宣称完整自动工作流收益。

## 冻结与执行

代码：experiments/evidence_relation_classifier/structured_utility.py。
输出：experiments/evidence_relation_classifier/outputs/structured-utility-20261124/。
运行前保存runtime.json、truth.json、plan.json，冻结输入、真值、模型、adapter、规则、
runner代码和生成messages哈希。生成原文与逐次调用状态fsync持久化，最多300秒子进程超时。
评分保留12条固定分母，缺失或非法生成不算正确；分别记录正确、错误明确判断、无必要不足。
不调整Prompt/规则后重包装成绩。首次沙箱MLX导入失败保留failure.json与worker.log，
发生于调用账本创建/推理之前；随后原配置以本机GPU执行，单独保存gpu-retry.log。
本地模型没有API费用；无重训、无自动晋级。

## 首次结果与失败归因

12/12生成完成、12/12格式合法；调用账本24条started/finished状态与完成哈希一致。
原模型提示9/12正确；组合方案12/12正确。规则覆盖8/12，未覆盖4条回退同一原始模型结果。
模型在规则覆盖部分5/8正确，在语义回退部分4/4正确。
原模型无必要insufficient为2/12、错误明确判断为1/12；组合分别0/12、0/12。
按“本应明确回答”的8条计算，无必要insufficient为2/8→0/8；
按“本应证据不足”的4条计算，错误明确判断为1/4→0/4。
这些是本次开发案例计数，不是泛化置信区间或人工效率改善证明。

保留的三条模型错误：

- PP-SU-D-001：存储查询已有3条退款事件，仅采集完整性未知；原模型答insufficient，
  但命题问“没有存储记录”，已有记录足以refuted。
- PP-SU-D-002：采集延迟但已有2条通知记录，原模型同样过度insufficient；辅助判断refuted。
- PP-SU-D-008：采集器在观察窗结束前停止、查询0条；模型错误supported，辅助判断insufficient。

因此本轮改善同时来自减少过度弃答和阻止无依据断言，并非全部回答insufficient。
没有重训或调Prompt；旧微调失败原样保留。12/12仅在手工结构化事实和显式路由条件下成立，
案例构造本身偏向规则适用问题，不能包装为系统整体提升、独立测试满分或微调成功。

运行输入总计4,440 token；模型生成累计16.84秒（不含加载等开销），实际12次本地生成，0付费API。
未单独记录输出token，不臆造费用或端到端延迟。两方案复用同一批预测进行配对，
因此本次没有实际节省8次模型调用；仅可说明未来路由理论上可能减少调用，尚未验证。

相关自动化60 passed；包含新增数据/覆盖检查和评分固定分母测试。Ruff/diff通过。
默认API/Agent路径未改；当前可以采用的结论是“在可追踪查询计数场景，确定性规则比
让语义分类器再次推断计数含义更稳健”。真实人工工作量、自动字段提取和业务收益仍未验证。
下一步应把已验证的规则作为显式可选审阅路径接入实际调用，再用真实工具返回与故障场景验收，
保持语义回退和人工复核，不继续围绕这12条调参。

## 可选真实工具API接入（2026-11-24）

新增`app/api/event_review.py`，在`app/main.py`注册只读接口：
`POST /v1/investigations/{investigation_id}/reviews/event-absence`。
请求为AbsenceClaim（kind、subject、event、scope、start/end）；subject必须匹配路径。
输入不能提交authenticated/authoritative/count等内部结果字段。
API → EventAbsenceTool → EventAbsenceRepository → PostgreSQL → structured_review → 回执。
显式调用时才执行，不改变默认Agent路由；无模型、审批状态或数据库写入。

示例请求体：

```json
{
  "kind": "absence",
  "subject": "investigation:pp-g-001",
  "event": "__productpulse_nonexistent_event_probe__",
  "scope": {"platform": "android"},
  "start": "2026-06-10T00:00:00Z",
  "end": "2026-06-17T00:00:00Z"
}
```

返回EventAbsenceReview包含receipt/evidence/decision；count=0时仍为insufficient。
参数/回执不符422、调查不存在404、查询取消504、数据库连接故障503；错误不返回原始异常文本。
继承已有连接3秒与SQL statement_timeout 5秒设置，无重试。SQL超时由PostgreSQL取消语句，
不是只停止HTTP等待；本轮用QueryCanceled故障注入验证映射，没有额外制造真实慢查询。
未实现整个HTTP请求总时限、认证鉴权、限流或公网部署；定位仍为本地Portfolio接口。

边界：这一接口只接受结构化事件缺失命题，不能自动把任意known_facts原文映射成请求。
不支持语义请求会拒绝，不自动调用LoRA；既有语义审阅入口保留，尚未统一为自动路由。
此前12案例的组合方案是离线配对计算，不能声称这里已完整复现自动模型回退。
API返回的查询回执不自动持久化，调用方需保存；此前CLI继续支持排他写入审计文件。

验证：

```sh
.venv/bin/python -m pytest tests/test_event_review_api*.py tests/test_event_absence*.py tests/test_structured_review.py tests/test_statement_review.py tests/test_source_binding*.py tests/test_source_attestation.py tests/test_structured_utility.py
```

73 passed，含新增8项输入/故障测试、1项真实PostgreSQL API集成（零记录、越界、健康端点）。
相关Ruff与git diff --check通过。1项Starlette/httpx弃用警告保留，当前不影响测试结果。
故障映射为注入测试，不能宣称真实数据库断连恢复或生产可靠性全部验证。
未进行付费调用、新训练、历史评估修改或Git提交。
