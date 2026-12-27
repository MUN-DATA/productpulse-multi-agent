# ProductPulse Multi-Agent

ProductPulse is an evidence-driven product investigation system for product managers and release owners. It uses
behavioral events, customer feedback, and change records to investigate reported metric anomalies, rank root-cause
hypotheses, and prepare validation plans. All business data is synthetic and all external actions are Mock artifacts.

**Stack:** Python · FastAPI · LangGraph · PostgreSQL · Docker Compose · pytest

## Run the interactive investigation

![Android signup investigation and approval preview](docs/live-demo.png)

With the project installed in an activated Python environment and Docker running:

```sh
docker compose up -d --wait db
export DATABASE_URL=postgresql://productpulse:productpulse_local_only@127.0.0.1:55432/productpulse_dev
python -m scripts.setup_checkpoint
python -m uvicorn app.api.live_demo:app --host 127.0.0.1 --port 8092
```

Open [the local workbench](http://127.0.0.1:8092/), start PP-G-001 and inspect the evidence.
Refresh the task URL before approving or rejecting. Each new investigation gets its own thread.
The live graph reads seeded synthetic data and streams node completions. The review uses a
fixed script with no model calls. Times are cumulative from start, not per-node durations.
PostgreSQL retains checkpoints and decisions. Approval creates a **Mock** draft only.
This unauthenticated, single-worker demo must stay on loopback.

## Inspect a missed approval offline

![Side-by-side investigation review](docs/investigation-preview.png)

Run `python scripts/build_investigation_demo.py` with Python 3.11+ and open
`output/productpulse/index.html` in a browser. No server, database, API key or model call is required.
Keep the generated file in place to follow relative links to the frozen JSON and validation records.

Select **复盘审批漏判** to inspect PP-H-002, round 3. Compare the approval flags, expand each
hypothesis to inspect supporting and conflicting evidence IDs, then open the gate details.
The viewer pairs 48 completed synthetic holdout runs. It shows historical model decisions,
not live approvals or writes. [Recovery tests](docs/FAILURE_RECOVERY_VALIDATION.zh-CN.md)
document separate process-restart and idempotency checks.

## Features

- Conditional routing and parallel investigation by Behavior, Feedback, and Change specialists.
- Typed evidence with stable source IDs, time windows, scope, and provenance.
- Bounded investigation, deterministic approval policy, durable checkpoints, and human approval before writes.
- Transactional Mock artifact creation, idempotent retries, and auditable approval decisions.
- Additional workflows for opportunity discovery and pre-release risk review.
- Reproducible synthetic datasets, isolated evaluation truth, and real-model comparison against a Single Agent baseline.

The project treats diagnoses as evidence-supported hypotheses. ProductPulse consumes reported anomalies and leaves
causal validation to follow-up investigation or experiments.

## Architecture

```mermaid
flowchart LR
    T[Reported anomaly] --> C[Coordinator]
    C --> B[Behavior analyst]
    C --> F[Feedback analyst]
    C --> H[Change analyst]
    B --> E[Evidence set]
    F --> E
    H --> E
    E --> N[Default synthesis]
    E -. experimental .-> R[Reviewer]
    N --> P[Deterministic action policy]
    R --> P
    P -->|incomplete or risky| X[Blocked / follow-up]
    P -->|draft ready| I[LangGraph interrupt]
    I --> A[Human approval]
    A -->|approve| W[Idempotent Mock artifact + audit]
    A -->|reject| J[Decision audit]
```

PostgreSQL roles separate runtime evidence, evaluator-only Golden truth, trace writes, workflow writes, and LangGraph
checkpoint state. Failure-injection tests cover recovery across process termination, response loss after commit,
and concurrent identical or conflicting approval requests.

[Architecture and boundaries](docs/ARCHITECTURE.md) · [Recovery validation](docs/FAILURE_RECOVERY_VALIDATION.zh-CN.md)

## Evaluation

The formal Sol evaluation used 20 synthetic diagnostic cases and four approaches, with one run per case per approach.
The 80 successful model runs cost an estimated **$3.054724** in total.

| Approach | Top-1 semantic review | Deterministic gate |
| --- | ---: | ---: |
| Direct LLM sanity check | 11/20 | 0/20 |
| Single Agent baseline | 20/20 | 6/20 |
| Multi-Agent with Reviewer | 19/20 | 14/20 |
| Multi-Agent without Reviewer | 20/20 | 19/20 |

Top-1 labels came from approach-hidden, Codex-assisted rubric review. An independent human review was unavailable.
The deterministic gate evaluates machine-checkable requirements, including evidence coverage and approval behavior.
The No-Reviewer path also had the lowest estimated cost and latency among the three approaches with internal tools.
The separate Reviewer decreased ranking quality on one case and remains experimental. These results supported the
choice of default architecture on this suite.

An eight-case synthetic holdout subsequently compared Single Agent and No-Reviewer over three repetitions. The
48 completed runs yielded deterministic gate pass counts of **4/24** and **23/24** respectively. An AI-assisted,
nonblind semantic review and a missed approval case informed later governance fixes. The original results are preserved.

| Evaluation asset | Status |
| --- | --- |
| 20-case formal evaluation | Completed, results frozen |
| 8-case holdout | Completed, results frozen |
| 36-case PP-H2 holdout, 216 scheduled workflow runs | Mock validation completed historically. Paid evaluation pending a fresh readiness check |

[Formal report](docs/PHASE5_FORMAL_EVALUATION_REPORT.zh-CN.md) · [Holdout report](docs/HOLDOUT_EVALUATION_REPORT.zh-CN.md) · [Governance fixes](docs/POST_HOLDOUT_REMEDIATION.zh-CN.md) · [PP-H2 protocol](docs/HOLDOUT2_EVALUATION_PROTOCOL.zh-CN.md)

## Quick start

Requirements: Docker with Compose v2.

```bash
make demo
docker compose ps
make demo-smoke
```

- [API health](http://localhost:8000/health)
- [Interactive API documentation](http://localhost:8000/docs)

The demo uses a dedicated `productpulse_dev` container database exposed on host port `55432`. It runs without an API
key or paid model calls. Use `make down` to stop the services. `make reset` deletes the dedicated demo volume and
rebuilds it from synthetic migrations and seeds.

For local development, use Python 3.11–3.13 and a dedicated PostgreSQL database named `productpulse_dev`.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
```

Apply the migrations and seeds in the order shown in `scripts/docker-init-database.sh`, then run:

```bash
.venv/bin/python -m pytest
.venv/bin/uvicorn app.main:app --reload
```

Paid evaluations use explicit local model credentials and cost authorization. The optional event-absence review API
at `/v1/investigations/{investigation_id}/reviews/event-absence` provides read-only PostgreSQL evidence and a review
suggestion for a scoped event claim. A zero count with unknown collection completeness yields insufficient evidence.
[API request example and validation](docs/STRUCTURED_UTILITY_DEVELOPMENT.zh-CN.md).

## Optional model adaptation experiment

The isolated experiment explores QLoRA on Qwen3 models using MLX-LM, with family-separated synthetic data, frozen
checkpoints, raw prediction records, and class-level evaluation. The task is evidence-relation or observable-claim
classification, depending on the experiment version.

- Initial four-class Qwen3-0.6B development result: Macro-F1 0.8576, with contradict recall 0.5625 against a 0.85 gate.
- Later three-class Qwen3-1.7B experiment: the three training seeds scored 31/36, 31/36, and 29/36 on the first frozen
  semantic test. One seed missed the minimum class-recall gate.
- Latest targeted development comparison: the base model scored 9/18 and the adapted model 14/18 on new relation
  expressions. Authority-source selection remained 3/6 for both, and the generalization gate remains unmet.

The model adapter is experimental. Its optional offline review hints require human review. The default investigation
workflow, approval system, and event-absence API use their existing deterministic controls. The original four-class
PP-FT-T test and PP-FT-I integration remain pending. Model weights and machine-specific training outputs are local;
source, synthetic evaluation assets, and reported results are in the repository.

[Experiment protocol](docs/FINE_TUNING_EVALUATION_PROTOCOL.zh-CN.md) · [Frozen test failure analysis](docs/FINE_TUNING_V3_FAILURE_DIAGNOSIS.zh-CN.md) · [Latest diagnostic](docs/FINE_TUNING_BINDING_PROBE.zh-CN.md)

## Repository guide

- `app/multi_agent/`: LangGraph orchestration, specialists, synthesis, approval and workflow writes.
- `app/opportunity/` and `app/release_risk/`: additional review workflows.
- `app/evaluation/`, `evaluation/` and `artifacts/evaluation/`: scoring, frozen suites and preserved evidence.
- `sql/`: guarded schema migrations, reconstructable synthetic data and validations.
- `experiments/evidence_relation_classifier/`: isolated model adaptation experiments.
- `docs/`: architecture, evaluation reports, engineering decisions and demo guide.

## Verification status

Core workflows and recovery scenarios have been verified in the synthetic local environment. The local regression
on 2026-12-18 completed **431/431 tests passing**, including database integration and process-failure scenarios.
A clean source-tree check completed 421/421 portable tests passing, with ten machine-specific checks requiring
ignored historical training outputs exercised in the local suite. PP-H2 planning is available without paid calls, and strict execution preflight still rejects drift against the
historical frozen dependency manifest. See the [engineering issue log](docs/ENGINEERING_ISSUE_LOG.zh-CN.md) for
verification details.

The portfolio scope is a local synthetic-data system. Live company data, production deployment, and measured business
impact remain outside its verified scope.
