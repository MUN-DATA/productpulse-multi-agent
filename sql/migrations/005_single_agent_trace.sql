BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE TABLE runtime.agent_runs (
    run_id text PRIMARY KEY,
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id),
    approach text NOT NULL CHECK (approach IN ('single_agent')),
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed', 'budget_exceeded')),
    model_name text NOT NULL CHECK (btrim(model_name) <> ''),
    prompt_version text NOT NULL CHECK (btrim(prompt_version) <> ''),
    max_steps integer NOT NULL CHECK (max_steps > 0),
    max_input_tokens integer NOT NULL CHECK (max_input_tokens >= 0),
    max_output_tokens integer NOT NULL CHECK (max_output_tokens >= 0),
    max_cost_usd numeric(12, 6) NOT NULL CHECK (max_cost_usd >= 0),
    used_steps integer NOT NULL DEFAULT 0 CHECK (used_steps >= 0),
    input_tokens integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    estimated_cost_usd numeric(12, 6) NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    started_at timestamptz NOT NULL,
    completed_at timestamptz,
    latency_ms integer CHECK (latency_ms IS NULL OR latency_ms >= 0),
    selected_sources text[] NOT NULL DEFAULT ARRAY[]::text[],
    output jsonb,
    error_type text,
    error_message text,
    is_dry_run boolean NOT NULL DEFAULT false,
    CHECK (output IS NULL OR jsonb_typeof(output) = 'object'),
    CHECK ((status = 'running' AND completed_at IS NULL) OR status <> 'running')
);

CREATE INDEX agent_runs_investigation_started_idx
    ON runtime.agent_runs (investigation_id, started_at DESC);

CREATE TABLE runtime.agent_steps (
    step_id text PRIMARY KEY,
    run_id text NOT NULL REFERENCES runtime.agent_runs(run_id) ON DELETE CASCADE,
    step_index integer NOT NULL CHECK (step_index > 0),
    step_kind text NOT NULL CHECK (step_kind IN ('model', 'tool')),
    step_name text NOT NULL CHECK (btrim(step_name) <> ''),
    status text NOT NULL CHECK (status IN ('completed', 'failed')),
    started_at timestamptz NOT NULL,
    completed_at timestamptz NOT NULL,
    latency_ms integer NOT NULL CHECK (latency_ms >= 0),
    input_summary jsonb NOT NULL,
    output_summary jsonb,
    input_tokens integer NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens integer NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    estimated_cost_usd numeric(12, 6) NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    error_type text,
    error_message text,
    UNIQUE (run_id, step_index),
    CHECK (jsonb_typeof(input_summary) = 'object'),
    CHECK (output_summary IS NULL OR jsonb_typeof(output_summary) = 'object'),
    CHECK (completed_at >= started_at)
);

DO $role_setup$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'productpulse_trace_writer') THEN
        CREATE ROLE productpulse_trace_writer
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION;
    END IF;
END
$role_setup$;

GRANT productpulse_trace_writer TO CURRENT_USER;
GRANT CONNECT ON DATABASE productpulse_dev TO productpulse_trace_writer;
GRANT USAGE ON SCHEMA runtime TO productpulse_trace_writer;
GRANT SELECT ON runtime.investigations TO productpulse_trace_writer;
GRANT SELECT, INSERT, UPDATE ON runtime.agent_runs TO productpulse_trace_writer;
GRANT SELECT, INSERT ON runtime.agent_steps TO productpulse_trace_writer;
REVOKE ALL ON SCHEMA evaluation FROM productpulse_trace_writer;
REVOKE ALL ON ALL TABLES IN SCHEMA evaluation FROM productpulse_trace_writer;

COMMIT;
