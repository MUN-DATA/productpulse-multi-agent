# ProductPulse Multi-Agent

ProductPulse is a portfolio-grade, evidence-driven product investigation system. It accepts an anomaly or review
task, retrieves synthetic behavior, feedback, and change evidence, coordinates bounded specialist analysis, and
produces reviewable hypotheses or Mock artifacts behind human approval.

The project demonstrates LangGraph orchestration, deterministic safety controls, PostgreSQL isolation, durable
checkpoints, evaluation, and honest failure analysis. It does **not** claim automatic causal discovery or
production validation.

## What is verified

An optional [offline statement-review prototype](docs/STATEMENT_REVIEW_SHADOW.zh-CN.md)
now connects explicit `known_facts` citations to the frozen local classifier. Predictions
are non-authoritative review hints with original evidence, never causal or approval decisions.
Ten boundary tests and one synthetic local-model smoke run passed; model generalization
and reviewer productivity remain unverified. The default API is unchanged.

Fine-tuning v2 task/data design is **In Progress**: a separate observable-claim task has
36 synthetic draft pairs across 12 contrast families, with labels and semantic overlap still
awaiting independent human review. A 36-call local zero-shot development diagnostic completed:
strict correct counts were 9/24 on the proposed training partition and 1/12 on development;
10 outputs violated the schema. A fixed three-example development comparison improved strict
correctness to 5/12 and schema validity to 12/12, but insufficient recall remained 0/4.
A bounded 24-update training-fit diagnostic scored 19/24. A matched 72-update run then reached
24/24 on training replay and 8/12 on the existing development set (Macro-F1 0.6762,
12/12 schema-valid), versus 5/12 for the fixed Few-shot baseline. This is a one-seed,
four-family development result, not independent test validation. See the
[expanded development protocol](docs/FINE_TUNING_V2_EXPANDED_PROTOCOL.zh-CN.md): 54 additional
synthetic pairs were authored; on 18 new development pairs the existing LoRA and Few-shot
both scored 11/18, with different class tradeoffs. Three-seed training configs are prepared,
but the first expanded-data seed failed its development gate (59/60 training, 6/12 old development,
18/18 new development). A subsequent relation-expression candidate scored 60/60, 7/12 and
14/18 respectively and was also rejected. No additional seeds were run. The
[v3 boundary experiment](docs/FINE_TUNING_V3_BOUNDARY_PROTOCOL.zh-CN.md) separates deterministic
calculations from semantic classification, preserving all cases in system-level scoring.
The completed single-seed v3 run scored 45/45 on training replay and 21/21 on semantic
development, versus 14/21 for the same-base Few-shot comparator. All arms shared nine
deterministic development decisions; hybrid results were 20/30 zero-shot, 23/30 Few-shot,
and 30/30 LoRA. The 108 local generations and completion hashes were checked, and 77
related tests passed. This is a redesigned task on reused development assets, not an
independent test or a production result. Multi-seed validation, a new task-matched held-out
test, and optional runtime integration remain pending. The
[stability and held-out protocol](docs/FINE_TUNING_V3_STABILITY_HOLDOUT.zh-CN.md) is now
In Progress: two prespecified fresh-base repetitions, followed only on a successful
stability gate by 36 newly frozen synthetic semantic pairs. No new quality result is
claimed before the run completes. The first repetition attempt timed out before saving
final weights; a separate repair attempt uses a 60-minute training cap and saves weights
every 30 steps, with unchanged training data and update count. Only complete 180-step
weights may be evaluated; the failed attempt remains preserved. See also the
[nonblind review and diagnostic](docs/FINE_TUNING_V2_REVIEW.zh-CN.md) and
[v2 task design](docs/FINE_TUNING_V2_TASK_DESIGN.zh-CN.md); this does not supersede historical failures.

- Post-release anomaly diagnosis across 20 synthetic quality cases.
- Four-way formal comparison: Direct LLM, Single Agent, Multi-Agent, and No-Reviewer ablation.
- Conditional routing and parallel Behavior, Feedback, and Change specialists.
- Evidence review, bounded follow-up, deterministic HITL, interrupt/resume, audit, and idempotent Mock writes.
- Cross-process checkpoint recovery, committed-response-loss replay, and serialized concurrent approval decisions.
- Opportunity discovery that discounts duplicated feedback and requires behavior support.
- Pre-release risk review that blocks missing guardrails, monitoring, staged rollout, rollback, or unresolved risk.
- FastAPI, PostgreSQL 18, Docker Compose, SQL migrations/Seed, and 251 automated tests.

All business data in this repository is explicitly synthetic.

## Quick start with Docker

Requirements: Docker with Compose v2.

```bash
make demo
docker compose ps
make demo-smoke
```

Open:

- API health: <http://localhost:8000/health>
- Interactive OpenAPI: <http://localhost:8000/docs>

The default Docker demo does not receive `OPENAI_API_KEY` and cannot spend model credits. It initializes a dedicated
container database named `productpulse_dev`; host port `55432` is used to avoid colliding with a local PostgreSQL.

Stop the services with `make down`. `make reset` intentionally removes only the named ProductPulse Docker volume and
rebuilds the demo from migrations and Seed.

## Local development

Python 3.11–3.13 and a dedicated PostgreSQL database named `productpulse_dev` are required.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
```

Never point `DATABASE_URL` at another project's database. Apply migrations in numeric order, then the representative
and Phase 6 Seed files. The Docker initialization script is the executable reference for that sequence.

```bash
make verify
.venv/bin/uvicorn app.main:app --reload
```

Paid evaluation scripts require an explicit model, a local API key, and a cost authorization argument. Tests and the
Docker demo never call paid models by default.

## Architecture

```mermaid
flowchart LR
    T[Anomaly or review task] --> C[Deterministic coordinator]
    C --> B[Behavior analyst]
    C --> F[Feedback analyst]
    C --> H[Change analyst]
    B --> E[Evidence set with stable IDs]
    F --> E
    H --> E
    E --> N[Default No-Reviewer synthesis]
    E -. experimental .-> R[Reviewer]
    N --> P[Deterministic action policy]
    R --> P
    P -->|incomplete or risky| X[Blocked / bounded follow-up]
    P -->|draft ready| I[LangGraph interrupt]
    I --> A[Product or release owner]
    A -->|approve| W[Idempotent Mock artifact + audit]
    A -->|reject| J[Decision audit only]
```

PostgreSQL roles isolate runtime evidence, evaluator-only Golden truth, trace writes, workflow writes, and LangGraph
checkpoint state. LLMs never receive database write permission.

More detail: [architecture and boundaries](docs/ARCHITECTURE.md).
The tested failure windows and non-production limits are recorded in the
[recovery validation report](docs/FAILURE_RECOVERY_VALIDATION.zh-CN.md).

## Evaluation result

The formal Sol batch ran 20 cases across four approaches, 80 successful calls, for an estimated total of `$3.054724`
under the authorized `$4.00` cap.

| Approach | Blind-review Top-1 | Deterministic gate |
| --- | ---: | ---: |
| Direct LLM sanity check | 11/20 | 0/20 |
| Single Agent baseline | 20/20 | 6/20 |
| Full Multi-Agent | 19/20 | 14/20 |
| No-Reviewer ablation | 20/20 | 19/20 |

The project does not claim that Multi-Agent universally wins. The Reviewer degraded one case, increased cost and
latency, and is therefore an explicit experimental branch; No-Reviewer is the default core path. See the
[formal evaluation report](docs/PHASE5_FORMAL_EVALUATION_REPORT.zh-CN.md) and
[engineering issue log](docs/ENGINEERING_ISSUE_LOG.zh-CN.md).

An eight-case independent synthetic holdout was frozen before execution. Single Agent and No-Reviewer completed
48 comparable Sol calls for `$1.708784`: deterministic gates were `4/24` and `23/24`, respectively. No-Reviewer
also had lower estimated cost and latency, but one experiment-draft run missed required HITL. The semantic review
was Codex-assisted and unblinded, not an independent human blind review. See the
[holdout report](docs/HOLDOUT_EVALUATION_REPORT.zh-CN.md) and
[protocol](docs/HOLDOUT_EVALUATION_PROTOCOL.zh-CN.md).

The two holdout failures were subsequently converted into generic development regressions. Deterministic approval
v0.2 prevents a complete experiment draft from skipping HITL because of model readiness, and the evidence-role gate
keeps counter-signals out of positive support. The original holdout score remains frozen; these remediations are
offline-verified, not a new paid holdout result. See the
[post-holdout remediation record](docs/POST_HOLDOUT_REMEDIATION.zh-CN.md).

The post-remediation PP-H2 suite now freezes 36 new multi-source synthetic cases, 65,904 reconstructable events,
three repetitions, and a 216-workflow-run Single Agent versus default No-Reviewer protocol. Leakage checks,
evaluator/runtime role isolation, asset hashes, a zero-cost 216-run structural Mock, staged raw/pre-/post-governance
scoring, and the anonymous review-packet template are verified. No PP-H2 paid model run or quality result exists yet.
The pre-run credibility audit exposed five accounting/scoring/fairness defects; these were repaired without changing
cases or prompts. The runner now uses a durable per-attempt ledger, fixed per-run limits, full execution/environment
hashes, failure-inclusive scheduled denominators, and non-overwriting citation-role scoring. Raw/pre HITL for
No-Reviewer is explicitly N/A, not inferred from advisory readiness.
See the [readiness audit and remediation](docs/HOLDOUT2_READINESS_AUDIT.zh-CN.md).
See the [PP-H2 protocol](docs/HOLDOUT2_EVALUATION_PROTOCOL.zh-CN.md) and
[first-stage preflight report](docs/HOLDOUT2_PREFLIGHT_REPORT.zh-CN.md).

An isolated post-Phase-7 fine-tuning experiment now defines `PP-FT-D`, frozen `PP-FT-T`, and reserved `PP-FT-I`
for hypothesis/evidence relation classification. Its synthetic data, leakage checks, deterministic rule baseline,
metrics, local MLX-LM QLoRA training, checkpoint comparison, and strict structured-output evaluation are verified.
The best `Qwen3-0.6B` development checkpoint reached Macro-F1 `0.8576`, but `contradict` recall was only `0.5625`
and failed the predeclared `0.85` safety gate. Adapted-model PP-FT-T evaluation and Runtime integration are therefore
deferred; no runtime improvement is claimed. PP-H2 is not used by this experiment. See the
[fine-tuning protocol](docs/FINE_TUNING_EVALUATION_PROTOCOL.zh-CN.md) and
[development report](docs/FINE_TUNING_DEVELOPMENT_REPORT.zh-CN.md).

A later Qwen3-1.7B candidate reached original-dev Macro-F1 `0.9845` but hard-dev contradict recall `0.50`.
A fixed-checkpoint, 576-generation development ablation reduced Macro-F1 to `0.8503` / `0.6861`
when removing the label-correlated `limitations` field. Adapter loading and token supervision checks passed;
the classification promotion gate did not. No held-out model test or runtime benefit is claimed.
See the [audited experiment and current validation limits](docs/FINE_TUNING_AUDIT_EXPERIMENT.zh-CN.md).

Further classifier tuning and runtime integration are now **Deferred** after a bounded inference diagnostic:
183 local generations across base/LoRA and flat/staged strategies failed the prospective all-class screen.
Training and evaluation artifacts remain available; no held-out model test or production benefit is claimed.
See the [stop-loss decision and complete limitations](docs/FINE_TUNING_STOP_LOSS_DIAGNOSTIC.zh-CN.md).

## Repository guide

- `app/multi_agent/`: routing, specialists, graph, review, HITL, approval policy, and workflow writes.
- `app/opportunity/`: deterministic opportunity discovery vertical slice.
- `app/release_risk/`: deterministic pre-release risk-review vertical slice.
- `app/evaluation/`: Golden readers, staged governance scoring, blind review, and formal batch controls.
- `sql/`: guarded migrations, reconstructable synthetic Seed, and database validations.
- `evaluation/` and `artifacts/evaluation/`: frozen suites and preserved results.
- `docs/`: phase decisions, failure analysis, architecture, demo, and interview material.
- `experiments/evidence_relation_classifier/`: isolated PP-FT data, baselines, QLoRA training, and evaluation.

## Project boundaries

- The MVP consumes anomaly tasks; it does not automatically detect anomalies.
- Outputs are evidence-supported hypotheses, not confirmed causal conclusions.
- External writes are limited to Mock Issue, Experiment, Opportunity, and Release Checklist records.
- Every action write requires preview, checkpoint, human decision, validation, idempotency, and audit.
- Synthetic verification is not production verification.

## Current status

Phases 0–7 are verified for the local synthetic-data scope. Cloud deployment and real enterprise data integration
remain intentionally outside the current verified scope.


### 可选事件缺失审阅（合成环境验证）

`POST /v1/investigations/{investigation_id}/reviews/event-absence` 接受显式事件、scope和时间窗，
只读查询PostgreSQL后返回证据回执与待复核判断；零记录不自动证明未发生。
不改变默认Agent、审批或写入，不自动调用模型。请求示例及限制见
[结构化辅助开发验证](docs/STRUCTURED_UTILITY_DEVELOPMENT.zh-CN.md)。
