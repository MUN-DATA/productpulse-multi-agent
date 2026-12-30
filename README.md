# ProductPulse Multi-Agent

**Why did Android signups drop after a release?** ProductPulse helps a release owner investigate a reported
change by comparing user behavior, customer feedback and deployment history. Each ranked hypothesis links
to the evidence for and against it, so the owner can decide what to test next.

**Python · FastAPI · LangGraph · PostgreSQL · Docker Compose · pytest**

Built by [MUN-DATA](https://github.com/MUN-DATA) · [Quick start](#quick-start) · [Architecture](#architecture) · [Evaluation](#evaluation)

![Android signup investigation and approval preview](docs/live-demo.png)

The demo uses synthetic data. It starts with an anomaly supplied by the user and proposes explanations
for review. A human must approve each simulated write. No action reaches a production system.

## How an investigation works

1. **Route the question.** The coordinator selects the relevant specialists and runs independent checks in parallel.
2. **Compare evidence.** Source IDs, time windows and population filters let reviewers trace conflicting findings back to individual records.
3. **Review the draft.** A deterministic policy blocks incomplete or risky actions. LangGraph pauses eligible drafts for approval and stores a checkpoint in PostgreSQL.
4. **Resume safely.** Approval creates a mock artifact and an audit record. Retrying the request cannot create a second copy. Rejection records only the decision.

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

The evaluation compares a single-agent baseline with multi-agent workflows with and without a separate
reviewer. It checks hypothesis ranking, evidence coverage and whether the workflow requests human approval
when required. The offline viewer below shows how to trace a missed approval back to the original decision.

All cases are synthetic. Production impact has not been measured.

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

## Run the interactive investigation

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

## Local development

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

## Repository guide

- `app/multi_agent/`: LangGraph orchestration, specialists, synthesis, approval and workflow writes.
- `app/opportunity/` and `app/release_risk/`: additional review workflows.
- `app/evaluation/`, `evaluation/` and `artifacts/evaluation/`: scoring, frozen suites and preserved evidence.
- `sql/`: guarded schema migrations, reconstructable synthetic data and validations.
- `experiments/evidence_relation_classifier/`: isolated model adaptation experiments.
- `docs/`: architecture, evaluation reports, engineering decisions and demo guide.
