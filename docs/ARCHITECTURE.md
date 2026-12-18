# ProductPulse Architecture and Engineering Boundaries

## Runtime path

1. An `InvestigationTask` fixes task kind, time windows, scope, requested action, and data snapshot.
2. The Coordinator uses deterministic routing to select only required specialists.
3. Specialists receive minimal source-specific context and use read-only repositories.
4. Tools return typed evidence with stable IDs, event/collection time, scope, provenance, and limitations.
5. LangGraph fans out selected specialists, merges partial failures, and checkpoints state.
6. The default No-Reviewer path synthesizes evidence; the Reviewer remains an explicit experiment.
7. Deterministic Python separates experiment-draft completeness from explicit blocking gaps and decides HITL;
   the No-Reviewer model's advisory `action_ready` flag cannot suppress approval for a complete draft.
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

PP-H2 adds an evaluator-only `evaluation.holdout2_truth` relation for Top-1/Top-3 alternatives, evidence-role truth,
source availability, blocking gaps, experiment completeness, causal-restraint anchors, and decision-usefulness
anchors. Its frozen Manifest contains both Seed and Golden specifications for reproducibility, but Runtime modules do
not import that catalog; paid execution receives only case IDs and loads evidence through least-privilege tools.

## PP-H2 evaluation boundaries

The 2026-09-18 readiness remediation adds a local append-only/fsync request ledger, independent of DB Trace and
workflow completion. SDK retries are disabled; retry/timeout/token/cost/dispatch limits come from the frozen Manifest.
Known provider usage and unknown-usage budget reservations are separate fields. Every scheduled outcome, including
engineering failures, is retained; summaries use the fixed 108-item denominator per approach and expose missing items.
Raw Provider text and full structured synthesis survive semantic validation failure. Pre-governance is an unmodified
projection; advisory readiness is not mapped to model HITL. No-Reviewer raw/pre HITL and full gate are N/A.
Role scoring preserves each citation, while hypothesis-specific entailment remains a semantic review task.
The lock now covers all local app/script execution dependencies, configuration, Python, and installed package versions.

- Single Agent and default No-Reviewer share the model, reasoning effort, Snapshot set, tools, final output Schema,
  per-run budget, timeout, retries, and three repetitions.
- A run record preserves raw model output, pre-governance output, governed final output, governance events, actual
  Provider attempts, specialist calls, tool calls, Token, cost, and latency.
- No-Reviewer automatically corrects counter evidence and audits the correction; Single Agent fails closed. Reports
  therefore separate governance contribution from orchestration contribution instead of treating their final-score
  difference as a pure multi-Agent gain.
- Frozen hashes cover the dataset, Seed, Prompt implementation, Schema, model adapter, tools, governance, Runner,
  and Evaluator. Snapshot or hash drift fails before the paid Client is constructed.

## Reliability boundaries

- Maximum model attempts, graph steps, follow-ups, timeout, and cost are bounded.
- A partial specialist failure is explicit state, not silently converted to success.
- Counter-evidence cannot be used as positive hypothesis support. The default path deterministically reclassifies
  same-scope signals as `contradict` and disjoint-scope signals as `scope_gap`, retaining an audit in graph state;
  comparison and Reviewer paths fail closed on the same violation.
- A follow-up runs at most once and repeats review only when it adds new evidence.
- Approval decisions and Mock artifacts commit in one PostgreSQL transaction.
- Decisions for the same workflow thread take a transaction-scoped advisory lock: identical concurrent requests
  converge on one result, while conflicting requests preserve the winner and reject the loser.
- A checkpointed approval can resume in a new operating-system process. If a process exits after the Mock write
  commits but before the response or next checkpoint, replay returns the existing result without a duplicate write.
- Seed scripts use stable IDs and retain referenced investigations so audit history remains valid.

These controls provide replay-safe, at-most-one durable Mock artifact for the tested local failure windows. They are
not a claim of distributed exactly-once execution, production SLA, or recovery from loss of the PostgreSQL system of
record.

## Important trade-off

The formal evaluation showed that adding a Reviewer did not improve the strongest baseline. The Reviewer moved a
broad funnel description above a concrete supported cause in PP-G-007. ProductPulse preserves that failure, defaults
to No-Reviewer, and keeps the Reviewer available only for future holdout-set experiments.

## Optional fine-tuned classifier boundary

The post-Phase-7 `Evidence Relation Classifier` is an isolated experiment, not part of the current runtime. It receives
one hypothesis and one evidence envelope and may suggest `support`, `contradict`, `scope_gap`, or experiment-only
`irrelevant`. PP-FT data is separated by scenario family into development, frozen classifier test, and future
integration sets; PP-H2 is not a training source.

The local Qwen3-0.6B 4-bit QLoRA development candidate is not promoted: although epoch3 reached dev Macro-F1
`0.8576` with valid JSON on every record, `contradict` recall was `0.5625`, below the frozen `0.85` safety gate.
PP-FT-T adapted-model evaluation and integration remain deferred.

Promotion requires a frozen comparison against deterministic rules and the same base model with Few-shot prompting.
Even after promotion, deterministic Python retains Evidence ID validation, approval, HITL, writes, and fail-closed
fallbacks. The classifier cannot overrule a database scope check or create an external action.
