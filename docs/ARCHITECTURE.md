# ProductPulse Architecture and Engineering Boundaries

## Runtime path

1. An `InvestigationTask` fixes task kind, time windows, scope, requested action, and data snapshot.
2. The Coordinator uses deterministic routing to select only required specialists.
3. Specialists receive minimal source-specific context and use read-only repositories.
4. Tools return typed evidence with stable IDs, event/collection time, scope, provenance, and limitations.
5. LangGraph fans out selected specialists, merges partial failures, and checkpoints state.
6. The default No-Reviewer path synthesizes evidence; the Reviewer remains an explicit experiment.
7. Deterministic Python decides whether a draft is blocked or must enter HITL.
8. Approval resumes from the checkpoint. Only a dedicated writer can create an idempotent Mock artifact and audit.

## Why rules and models are separated

LLMs handle semantic ambiguity: text interpretation, hypothesis generation, conflict explanation, and readable plans.
Python and SQL control calculations, permissions, time windows, retries, budgets, routing, approval state, and writes.
This prevents a fluent model response from overriding a release block, inventing a metric, or spending without bounds.

## PostgreSQL trust boundaries

- `productpulse_runtime_reader`: read-only synthetic runtime evidence; cannot read Golden truth.
- `productpulse_evaluator`: read-only Golden scoring fields; cannot read runtime evidence.
- `productpulse_trace_writer`: constrained Agent run and model-call trace writes.
- `productpulse_workflow_writer`: constrained follow-up, approval, and Mock artifact writes.
- `productpulse_checkpoint_writer`: isolated LangGraph checkpoint schema only.

Golden truth is joined with outputs only inside the evaluator after a run completes. It is never returned by tools or
included in model context.

## Reliability boundaries

- Maximum model attempts, graph steps, follow-ups, timeout, and cost are bounded.
- A partial specialist failure is explicit state, not silently converted to success.
- A follow-up runs at most once and repeats review only when it adds new evidence.
- Approval replay is idempotent; a conflicting replay is rejected.
- Seed scripts use stable IDs and retain referenced investigations so audit history remains valid.

## Important trade-off

The formal evaluation showed that adding a Reviewer did not improve the strongest baseline. The Reviewer moved a
broad funnel description above a concrete supported cause in PP-G-007. ProductPulse preserves that failure, defaults
to No-Reviewer, and keeps the Reviewer available only for future holdout-set experiments.
