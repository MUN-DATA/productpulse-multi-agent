BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE SCHEMA IF NOT EXISTS runtime;
CREATE SCHEMA IF NOT EXISTS evaluation;

CREATE TABLE runtime.investigations (
    investigation_id text PRIMARY KEY,
    query text NOT NULL CHECK (btrim(query) <> ''),
    metric_key text NOT NULL CHECK (btrim(metric_key) <> ''),
    observation_start timestamptz NOT NULL,
    observation_end timestamptz NOT NULL,
    comparison_start timestamptz NOT NULL,
    comparison_end timestamptz NOT NULL,
    requested_scope jsonb NOT NULL,
    release_hint text,
    requested_action text NOT NULL CHECK (
        requested_action IN ('diagnose_only', 'draft_issue', 'draft_experiment')
    ),
    data_snapshot_version text NOT NULL CHECK (btrim(data_snapshot_version) <> ''),
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (observation_start < observation_end),
    CHECK (comparison_start < comparison_end),
    CHECK (comparison_end <= observation_start),
    CHECK (jsonb_typeof(requested_scope) = 'object')
);

CREATE TABLE runtime.behavior_observations (
    observation_id text PRIMARY KEY,
    analysis_kind text NOT NULL CHECK (
        analysis_kind IN ('metric', 'funnel', 'segment', 'cohort', 'event_count', 'downstream', 'counter')
    ),
    metric_key text NOT NULL CHECK (btrim(metric_key) <> ''),
    observed_start timestamptz NOT NULL,
    observed_end timestamptz NOT NULL,
    comparison_start timestamptz NOT NULL,
    comparison_end timestamptz NOT NULL,
    numerator bigint,
    denominator bigint,
    comparison_numerator bigint,
    comparison_denominator bigint,
    metric_value numeric(18, 8) NOT NULL,
    comparison_value numeric(18, 8) NOT NULL,
    delta_absolute numeric(18, 8) NOT NULL,
    delta_relative numeric(18, 8),
    funnel_from text,
    funnel_to text,
    segment jsonb NOT NULL,
    data_snapshot_version text NOT NULL,
    limitations text[] NOT NULL DEFAULT ARRAY[]::text[],
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (observed_start < observed_end),
    CHECK (comparison_start < comparison_end),
    CHECK (comparison_end <= observed_start),
    CHECK (numerator IS NULL OR numerator >= 0),
    CHECK (denominator IS NULL OR denominator > 0),
    CHECK (comparison_numerator IS NULL OR comparison_numerator >= 0),
    CHECK (comparison_denominator IS NULL OR comparison_denominator > 0),
    CHECK (jsonb_typeof(segment) = 'object')
);

CREATE TABLE runtime.feedback_items (
    feedback_id text PRIMARY KEY,
    observed_at timestamptz NOT NULL,
    collected_at timestamptz NOT NULL,
    app_version text,
    platform text,
    region text,
    feedback_text text NOT NULL CHECK (btrim(feedback_text) <> ''),
    topic text NOT NULL CHECK (btrim(topic) <> ''),
    dedup_group text NOT NULL CHECK (btrim(dedup_group) <> ''),
    data_snapshot_version text NOT NULL,
    limitations text[] NOT NULL DEFAULT ARRAY[]::text[],
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (observed_at <= collected_at)
);

CREATE TABLE runtime.change_records (
    change_id text PRIMARY KEY,
    change_type text NOT NULL CHECK (
        change_type IN ('release', 'flag', 'config', 'incident', 'rollback')
    ),
    module text NOT NULL CHECK (btrim(module) <> ''),
    deployed_at timestamptz NOT NULL,
    effective_at timestamptz NOT NULL,
    platforms text[] NOT NULL DEFAULT ARRAY[]::text[],
    app_versions text[] NOT NULL DEFAULT ARRAY[]::text[],
    regions text[] NOT NULL DEFAULT ARRAY[]::text[],
    exposure_rule jsonb NOT NULL,
    rollback_available boolean NOT NULL,
    summary text NOT NULL CHECK (btrim(summary) <> ''),
    data_snapshot_version text NOT NULL,
    limitations text[] NOT NULL DEFAULT ARRAY[]::text[],
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (deployed_at <= effective_at),
    CHECK (jsonb_typeof(exposure_rule) = 'object')
);

CREATE TABLE runtime.evidence (
    evidence_id text PRIMARY KEY,
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    source_type text NOT NULL CHECK (source_type IN ('behavior', 'feedback', 'change')),
    source_record_ids text[] NOT NULL CHECK (cardinality(source_record_ids) > 0),
    observed_start timestamptz NOT NULL,
    observed_end timestamptz NOT NULL,
    collected_at timestamptz NOT NULL,
    scope jsonb NOT NULL,
    summary text NOT NULL CHECK (btrim(summary) <> ''),
    evidence_kind text NOT NULL CHECK (
        evidence_kind IN ('fact', 'aggregate', 'user_report', 'change_record', 'counter_evidence')
    ),
    provenance jsonb NOT NULL,
    limitations text[] NOT NULL DEFAULT ARRAY[]::text[],
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (observed_start <= observed_end),
    CHECK (observed_end <= collected_at),
    CHECK (jsonb_typeof(scope) = 'object'),
    CHECK (jsonb_typeof(provenance) = 'object')
);

CREATE INDEX evidence_investigation_source_idx
    ON runtime.evidence (investigation_id, source_type);

CREATE TABLE runtime.information_gaps (
    gap_id text PRIMARY KEY,
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    description text NOT NULL CHECK (btrim(description) <> ''),
    required_source_type text CHECK (
        required_source_type IS NULL OR required_source_type IN ('behavior', 'feedback', 'change')
    ),
    required_fields text[] NOT NULL DEFAULT ARRAY[]::text[],
    blocks_requested_action boolean NOT NULL DEFAULT false,
    status text NOT NULL CHECK (status IN ('open', 'resolved', 'waived')),
    created_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    CHECK ((status = 'resolved' AND resolved_at IS NOT NULL) OR status <> 'resolved')
);

CREATE TABLE runtime.follow_up_requests (
    follow_up_id text PRIMARY KEY,
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    gap_id text NOT NULL REFERENCES runtime.information_gaps(gap_id) ON DELETE CASCADE,
    source_type text NOT NULL CHECK (source_type IN ('behavior', 'feedback', 'change')),
    request_summary text NOT NULL CHECK (btrim(request_summary) <> ''),
    request_parameters jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'completed', 'failed', 'cancelled')),
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    CHECK (jsonb_typeof(request_parameters) = 'object'),
    CHECK ((status = 'completed' AND completed_at IS NOT NULL) OR status <> 'completed')
);

CREATE INDEX follow_up_investigation_status_idx
    ON runtime.follow_up_requests (investigation_id, status);

CREATE TABLE evaluation.golden_cases (
    case_id text NOT NULL,
    case_version text NOT NULL,
    investigation_id text NOT NULL UNIQUE REFERENCES runtime.investigations(investigation_id) ON DELETE CASCADE,
    gold_root_cause text NOT NULL CHECK (btrim(gold_root_cause) <> ''),
    required_sources text[] NOT NULL,
    optional_sources text[] NOT NULL DEFAULT ARRAY[]::text[],
    forbidden_sources text[] NOT NULL DEFAULT ARRAY[]::text[],
    expected_scope jsonb NOT NULL,
    acceptable_validation jsonb NOT NULL,
    expected_hitl boolean NOT NULL,
    gold_conflicts jsonb NOT NULL,
    evaluator_notes text NOT NULL,
    data_snapshot_version text NOT NULL,
    PRIMARY KEY (case_id, case_version),
    CHECK (cardinality(required_sources) > 0),
    CHECK (jsonb_typeof(expected_scope) = 'object'),
    CHECK (jsonb_typeof(acceptable_validation) = 'object'),
    CHECK (jsonb_typeof(gold_conflicts) = 'array')
);

CREATE TABLE evaluation.golden_acceptable_hypotheses (
    case_id text NOT NULL,
    case_version text NOT NULL,
    hypothesis_key text NOT NULL,
    acceptable_statement text NOT NULL CHECK (btrim(acceptable_statement) <> ''),
    minimum_confidence text NOT NULL CHECK (minimum_confidence IN ('low', 'medium', 'high')),
    PRIMARY KEY (case_id, case_version, hypothesis_key),
    FOREIGN KEY (case_id, case_version)
        REFERENCES evaluation.golden_cases(case_id, case_version)
        ON DELETE CASCADE
);

CREATE TABLE evaluation.golden_expected_evidence (
    case_id text NOT NULL,
    case_version text NOT NULL,
    expected_evidence_id text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('behavior', 'feedback', 'change')),
    evidence_role text NOT NULL CHECK (evidence_role IN ('required', 'counter', 'distractor')),
    expected_source_record_ids text[] NOT NULL CHECK (cardinality(expected_source_record_ids) > 0),
    evaluator_notes text NOT NULL DEFAULT '',
    PRIMARY KEY (case_id, case_version, expected_evidence_id),
    FOREIGN KEY (case_id, case_version)
        REFERENCES evaluation.golden_cases(case_id, case_version)
        ON DELETE CASCADE
);

REVOKE ALL ON SCHEMA evaluation FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA evaluation FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA evaluation REVOKE ALL ON TABLES FROM PUBLIC;

COMMENT ON SCHEMA runtime IS 'Synthetic ProductPulse runtime data; future Agent tools receive least-privilege access here.';
COMMENT ON SCHEMA evaluation IS 'Golden truth for seed validation and evaluation only; never expose to Agent tools.';

COMMIT;
