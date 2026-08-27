BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse validation on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DO $privilege_validation$
BEGIN
    IF has_schema_privilege('productpulse_trace_writer', 'evaluation', 'USAGE') THEN
        RAISE EXCEPTION 'Trace writer must not have evaluation schema access';
    END IF;
    IF NOT has_table_privilege('productpulse_trace_writer', 'runtime.agent_runs', 'INSERT') THEN
        RAISE EXCEPTION 'Trace writer must be able to insert agent runs';
    END IF;
    IF has_table_privilege('productpulse_trace_writer', 'runtime.investigations', 'UPDATE') THEN
        RAISE EXCEPTION 'Trace writer must not update investigations';
    END IF;
END
$privilege_validation$;

SET LOCAL ROLE productpulse_trace_writer;

INSERT INTO runtime.agent_runs (
    run_id, investigation_id, approach, status, model_name, prompt_version,
    max_steps, max_input_tokens, max_output_tokens, max_cost_usd,
    started_at, is_dry_run
) VALUES (
    'validation:phase2:trace',
    'investigation:pp-g-003',
    'single_agent',
    'running',
    'scripted-offline-test-model',
    'single-agent-v0.1',
    8, 20000, 5000, 0.50,
    now(), true
);

INSERT INTO runtime.agent_steps (
    step_id, run_id, step_index, step_kind, step_name, status,
    started_at, completed_at, latency_ms, input_summary, output_summary
) VALUES (
    'validation:phase2:trace:step:1',
    'validation:phase2:trace',
    1,
    'model',
    'select_tools',
    'completed',
    now(), now(), 0,
    '{"investigation_id":"investigation:pp-g-003"}'::jsonb,
    '{"selected_sources":["behavior","change"]}'::jsonb
);

UPDATE runtime.agent_runs
SET status = 'completed', completed_at = now(), latency_ms = 0, used_steps = 1
WHERE run_id = 'validation:phase2:trace';

RESET ROLE;

SELECT 'Phase 2 trace privilege validation passed' AS result;

ROLLBACK;
