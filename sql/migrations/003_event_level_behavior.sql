BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE TABLE runtime.product_events (
    event_id text PRIMARY KEY,
    user_id text NOT NULL CHECK (btrim(user_id) <> ''),
    session_id text NOT NULL CHECK (btrim(session_id) <> ''),
    event_name text NOT NULL CHECK (btrim(event_name) <> ''),
    occurred_at timestamptz NOT NULL,
    app_version text NOT NULL CHECK (btrim(app_version) <> ''),
    platform text NOT NULL CHECK (btrim(platform) <> ''),
    region text,
    os_version text,
    user_group text,
    properties jsonb NOT NULL DEFAULT '{}'::jsonb,
    data_snapshot_version text NOT NULL CHECK (btrim(data_snapshot_version) <> ''),
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (jsonb_typeof(properties) = 'object')
);

CREATE INDEX product_events_analysis_idx
    ON runtime.product_events (
        data_snapshot_version,
        occurred_at,
        event_name,
        platform,
        app_version
    );

CREATE TABLE runtime.behavior_analysis_specs (
    spec_id text PRIMARY KEY,
    data_snapshot_version text NOT NULL CHECK (btrim(data_snapshot_version) <> ''),
    analysis_kind text NOT NULL CHECK (
        analysis_kind IN ('metric', 'funnel', 'segment', 'cohort', 'event_count', 'downstream', 'counter')
    ),
    metric_key text NOT NULL CHECK (btrim(metric_key) <> ''),
    numerator_event text NOT NULL CHECK (btrim(numerator_event) <> ''),
    denominator_event text NOT NULL CHECK (btrim(denominator_event) <> ''),
    funnel_from text,
    funnel_to text,
    observed_filters jsonb NOT NULL,
    comparison_filters jsonb NOT NULL,
    output_scope jsonb NOT NULL,
    limitations text[] NOT NULL DEFAULT ARRAY[]::text[],
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    CHECK (jsonb_typeof(observed_filters) = 'object'),
    CHECK (jsonb_typeof(comparison_filters) = 'object'),
    CHECK (jsonb_typeof(output_scope) = 'object')
);

COMMIT;
