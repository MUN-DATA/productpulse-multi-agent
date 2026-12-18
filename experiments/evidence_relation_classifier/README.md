# ProductPulse Evidence Relation Classifier

This is an isolated post-Phase-7 experiment. It does not modify the ProductPulse runtime and it does not read,
rebuild, or score PP-H2. All records are synthetic.

## Research question

Can a small instruction model adapted with LoRA classify the relationship between one hypothesis and one evidence
item more reliably than a deterministic rule baseline and the same base model with few-shot prompting?

The four experiment-only labels are:

- `support`: the evidence supports the hypothesis in the relevant scope and time window;
- `contradict`: same-scope evidence directly weakens the hypothesis;
- `scope_gap`: the evidence is relevant but cannot be generalized to the target scope;
- `irrelevant`: the evidence concerns another feature, metric, or non-overlapping time window.

`irrelevant` is not silently added to the existing runtime citation contract. Runtime integration is deferred until a
frozen comparison demonstrates value.

## Dataset identities

- `PP-FT-D`: development data. It contains separate `train` and `dev` scenario families and may be used for
  training, threshold selection, and error analysis.
- `PP-FT-T`: frozen classifier test data. It must not be used for training, prompt selection, hyperparameter tuning,
  or remediation.
- `PP-FT-I`: integration scenarios reserved for testing an optional classifier inside the Reviewer path. It is not
  a substitute for the classifier test set.

Scenario families, not individual pairs, are the split unit. A family never appears in more than one split.

## Reproducible local workflow

The dataset build, validation, rule baseline, and metric evaluation use only the Python standard library:

```bash
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.dataset_builder --write
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.validate
.venv/bin/python -m experiments.evidence_relation_classifier.productpulse_ft.rule_baseline
```

Training dependencies are deliberately isolated from the main project and PP-H2 environment:

```bash
python -m venv .venv-ft
.venv-ft/bin/pip install -r experiments/evidence_relation_classifier/requirements-train.txt
```

The 1.7B pilot triggered the predeclared local-latency fallback. The development candidate is frozen to
`Qwen/Qwen3-0.6B` revision `c1899de289a04d12100db370d81485cdf75e47ca` and trained with MLX-LM 4-bit QLoRA.
The best development checkpoint reached Macro-F1 `0.8576`, but `contradict` recall was only `0.5625`; it therefore
failed the promotion gate. No adapted-model PP-FT-T run and no Runtime integration has been performed. See
`docs/FINE_TUNING_DEVELOPMENT_REPORT.zh-CN.md`.

A second development-only experiment added 256 paired hard-training examples and 96 isolated hard-development
examples for the `contradict`/`scope_gap` boundary. It also failed the gate: no checkpoint learned `scope_gap` on
hard-dev, and epoch 3 overfit (train loss `0.005`, combined-dev loss `0.170`). PP-FT-T and PP-H2 remained unread by
this remediation experiment. The failure is retained rather than hidden or tuned against the frozen test set.

A later capacity experiment converted the already cached Qwen3-1.7B weights to MLX 4-bit and trained Rank 8
adapters. The best original-dev checkpoint reached Macro-F1 `0.9845`, but only `0.50` contradict recall on the
paired hard-dev set. A final train-only remediation increased hard-dev contradict recall to `0.7917`, while original
dev contradict recall also settled at `0.7917`, below the predeclared `0.85` floor. Development tuning is now
stopped. No checkpoint was promoted, PP-FT-T remains unrun by adapted models, and Runtime integration remains
deferred.

## Promotion gate

The 2026-11-20 audit and fixed-v2 limitations ablation are documented in
`docs/FINE_TUNING_AUDIT_EXPERIMENT.zh-CN.md`, with machine-readable evidence under `audits/20261120/`.
The formal inference entry point is `productpulse_ft.predict_mlx`; it records immutable run journals.
Both inference CLIs currently block test/integration before model loading because the development gate failed.
Legacy PyTorch inference remains development-only. Three independent training seeds are still outstanding.

The classifier may become an optional `Evidence Classifier` only if the frozen PP-FT-T result:

1. improves Macro-F1 over both baselines;
2. does not reduce `contradict` or `scope_gap` recall below the configured safety floor;
3. preserves parseable structured output;
4. records latency, memory, and abstention coverage;
5. keeps approval, writing, evidence-ID validation, and HITL in deterministic Python.

The current candidate did not pass this gate. The experiment pipeline is `Verified`, while frozen model comparison
and Runtime integration are `Deferred`.
