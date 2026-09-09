BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse validation on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

INSERT INTO runtime.investigations (
    task_kind,
    investigation_id,
    query,
    metric_key,
    observation_start,
    observation_end,
    comparison_start,
    comparison_end,
    requested_scope,
    requested_action,
    data_snapshot_version
) VALUES (
    'opportunity_discovery',
    'validation:phase6-opportunity',
    'Validate the Phase 6 opportunity task contract.',
    'task_completion_rate',
    '2026-09-01T00:00:00Z',
    '2026-09-08T00:00:00Z',
    '2026-08-25T00:00:00Z',
    '2026-09-01T00:00:00Z',
    '{"platform":["web"]}'::jsonb,
    'draft_opportunity',
    'synthetic-phase6-validation'
);

INSERT INTO runtime.mock_artifacts (
    artifact_id,
    idempotency_key,
    investigation_id,
    artifact_type,
    payload
) VALUES (
    'validation:phase6-opportunity-artifact',
    repeat('0', 64),
    'validation:phase6-opportunity',
    'mock_opportunity',
    '{"is_synthetic":true}'::jsonb
);

DO $assertions$
DECLARE
    task_count integer;
    artifact_count integer;
BEGIN
    SELECT count(*) INTO task_count
    FROM runtime.investigations
    WHERE investigation_id = 'validation:phase6-opportunity'
      AND task_kind = 'opportunity_discovery'
      AND requested_action = 'draft_opportunity';

    SELECT count(*) INTO artifact_count
    FROM runtime.mock_artifacts
    WHERE artifact_id = 'validation:phase6-opportunity-artifact'
      AND artifact_type = 'mock_opportunity';

    IF task_count <> 1 OR artifact_count <> 1 THEN
        RAISE EXCEPTION 'Phase 6 task/artifact contract validation failed';
    END IF;
END
$assertions$;

ROLLBACK;
