BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE TABLE evaluation.holdout2_truth (
    case_id text NOT NULL,
    case_version text NOT NULL,
    primary_category text NOT NULL CHECK (
        primary_category IN (
            'convergent_multisource',
            'competing_hypotheses',
            'insufficient_evidence',
            'evidence_role_boundary',
            'temporal_noncausal',
            'aggregate_masking',
            'measurement_anomaly',
            'experiment_hitl_boundary'
        )
    ),
    reasoning_signature text NOT NULL UNIQUE CHECK (btrim(reasoning_signature) <> ''),
    source_availability jsonb NOT NULL CHECK (jsonb_typeof(source_availability) = 'object'),
    acceptable_top1_hypotheses text[] NOT NULL CHECK (cardinality(acceptable_top1_hypotheses) > 0),
    acceptable_top3_hypotheses text[] NOT NULL CHECK (
        cardinality(acceptable_top3_hypotheses) BETWEEN 1 AND 3
    ),
    evidence_role_truth jsonb NOT NULL CHECK (jsonb_typeof(evidence_role_truth) = 'object'),
    primary_conflicts text[] NOT NULL,
    information_gaps text[] NOT NULL,
    blocking_evidence_gaps text[] NOT NULL,
    experiment_draft_required_fields text[] NOT NULL,
    causal_restraint_required text[] NOT NULL,
    causal_claims_forbidden text[] NOT NULL,
    decision_usefulness_required text[] NOT NULL,
    PRIMARY KEY (case_id, case_version),
    FOREIGN KEY (case_id, case_version)
        REFERENCES evaluation.golden_cases(case_id, case_version)
        ON DELETE CASCADE
);

REVOKE ALL ON evaluation.holdout2_truth FROM PUBLIC;
GRANT SELECT ON evaluation.holdout2_truth TO productpulse_evaluator;

COMMENT ON TABLE evaluation.holdout2_truth IS
    'PP-H2 semantic and governance truth; evaluator-only and never a runtime source.';

COMMIT;
