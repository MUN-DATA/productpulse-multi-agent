BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

ALTER TABLE runtime.feedback_items
    ADD COLUMN IF NOT EXISTS requester_key text;

CREATE TABLE IF NOT EXISTS runtime.opportunity_candidates (
    candidate_id text PRIMARY KEY,
    investigation_id text NOT NULL
        REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    title text NOT NULL CHECK (btrim(title) <> ''),
    problem_statement text NOT NULL CHECK (btrim(problem_statement) <> ''),
    feedback_evidence_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    primary_behavior_evidence_id text,
    behavior_evidence_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    change_evidence_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    evidence_gaps text[] NOT NULL DEFAULT ARRAY[]::text[],
    eligible_sessions_if_no_behavior integer NOT NULL DEFAULT 1
        CHECK (eligible_sessions_if_no_behavior > 0),
    data_snapshot_version text NOT NULL CHECK (btrim(data_snapshot_version) <> ''),
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (
        primary_behavior_evidence_id IS NULL
        OR primary_behavior_evidence_id = ANY(behavior_evidence_ids)
    )
);

CREATE INDEX IF NOT EXISTS opportunity_candidates_investigation_idx
    ON runtime.opportunity_candidates (investigation_id, candidate_id);

CREATE TABLE IF NOT EXISTS evaluation.golden_opportunity_cases (
    case_id text PRIMARY KEY,
    case_version text NOT NULL,
    investigation_id text NOT NULL UNIQUE,
    expected_top_candidate_id text,
    expected_disposition text NOT NULL CHECK (
        expected_disposition IN ('validate', 'monitor', 'deprioritize')
    ),
    expected_hitl boolean NOT NULL,
    evaluator_notes text NOT NULL,
    data_snapshot_version text NOT NULL
);

GRANT SELECT ON runtime.opportunity_candidates TO productpulse_runtime_reader;
GRANT SELECT ON evaluation.golden_opportunity_cases TO productpulse_evaluator;

REVOKE ALL ON evaluation.golden_opportunity_cases FROM productpulse_runtime_reader;
REVOKE ALL ON runtime.opportunity_candidates FROM productpulse_evaluator;

COMMIT;
