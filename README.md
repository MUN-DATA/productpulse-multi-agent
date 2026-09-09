# ProductPulse Multi-Agent

ProductPulse is a portfolio-grade, evidence-driven product investigation system. It accepts an anomaly or review
task, retrieves synthetic behavior, feedback, and change evidence, coordinates bounded specialist analysis, and
produces reviewable hypotheses or Mock artifacts behind human approval.

The project demonstrates LangGraph orchestration, deterministic safety controls, PostgreSQL isolation, durable
checkpoints, evaluation, and honest failure analysis. It does **not** claim automatic causal discovery or
production validation.

## What is verified

- Post-release anomaly diagnosis across 20 synthetic quality cases.
- Four-way formal comparison: Direct LLM, Single Agent, Multi-Agent, and No-Reviewer ablation.
- Conditional routing and parallel Behavior, Feedback, and Change specialists.
- Evidence review, bounded follow-up, deterministic HITL, interrupt/resume, audit, and idempotent Mock writes.
- Opportunity discovery that discounts duplicated feedback and requires behavior support.
- Pre-release risk review that blocks missing guardrails, monitoring, staged rollout, rollback, or unresolved risk.
- FastAPI, PostgreSQL 18, Docker Compose, SQL migrations/Seed, and 190 automated tests.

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

## Repository guide

- `app/multi_agent/`: routing, specialists, graph, review, HITL, approval policy, and workflow writes.
- `app/opportunity/`: deterministic opportunity discovery vertical slice.
- `app/release_risk/`: deterministic pre-release risk-review vertical slice.
- `app/evaluation/`: Golden readers, scoring, blind review, and formal batch controls.
- `sql/`: guarded migrations, reconstructable synthetic Seed, and database validations.
- `evaluation/` and `artifacts/evaluation/`: frozen suites and preserved results.
- `docs/`: phase decisions, failure analysis, architecture, demo, and interview material.

## Project boundaries

- The MVP consumes anomaly tasks; it does not automatically detect anomalies.
- Outputs are evidence-supported hypotheses, not confirmed causal conclusions.
- External writes are limited to Mock Issue, Experiment, Opportunity, and Release Checklist records.
- Every action write requires preview, checkpoint, human decision, validation, idempotency, and audit.
- Synthetic verification is not production verification.

## Current status

Phases 0–7 are verified for the local synthetic-data scope. Cloud deployment and real enterprise data integration
remain intentionally outside the current verified scope.
