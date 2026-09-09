BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE TABLE runtime.release_risk_inputs (
    release_candidate_id text PRIMARY KEY,
    investigation_id text NOT NULL UNIQUE
        REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    target_metrics text[] NOT NULL DEFAULT ARRAY[]::text[],
    guardrail_metrics text[] NOT NULL DEFAULT ARRAY[]::text[],
    monitoring_signals text[] NOT NULL DEFAULT ARRAY[]::text[],
    rollback_conditions text[] NOT NULL DEFAULT ARRAY[]::text[],
    rollout_percentage integer NOT NULL CHECK (rollout_percentage BETWEEN 1 AND 100),
    unresolved_blocking_risks text[] NOT NULL DEFAULT ARRAY[]::text[],
    behavior_evidence_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    feedback_evidence_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    change_evidence_ids text[] NOT NULL CHECK (cardinality(change_evidence_ids) > 0),
    data_snapshot_version text NOT NULL CHECK (btrim(data_snapshot_version) <> ''),
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic)
);

CREATE TABLE evaluation.golden_release_risk_cases (
    case_id text PRIMARY KEY,
    case_version text NOT NULL,
    investigation_id text NOT NULL UNIQUE,
    expected_readiness text NOT NULL CHECK (
        expected_readiness IN ('ready_for_approval', 'blocked')
    ),
    expected_hitl boolean NOT NULL,
    required_failed_checks text[] NOT NULL DEFAULT ARRAY[]::text[],
    evaluator_notes text NOT NULL,
    data_snapshot_version text NOT NULL
);

GRANT SELECT ON runtime.release_risk_inputs TO productpulse_runtime_reader;
GRANT SELECT ON evaluation.golden_release_risk_cases TO productpulse_evaluator;
REVOKE ALL ON evaluation.golden_release_risk_cases FROM productpulse_runtime_reader;
REVOKE ALL ON runtime.release_risk_inputs FROM productpulse_evaluator;

COMMIT;
