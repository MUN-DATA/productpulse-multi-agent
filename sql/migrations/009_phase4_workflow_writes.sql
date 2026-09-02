BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE TABLE runtime.mock_artifacts (
    artifact_id text PRIMARY KEY,
    idempotency_key text NOT NULL UNIQUE,
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id),
    artifact_type text NOT NULL CHECK (artifact_type IN ('mock_issue', 'mock_experiment')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE runtime.approval_decisions (
    decision_id text PRIMARY KEY,
    thread_id text NOT NULL UNIQUE CHECK (btrim(thread_id) <> ''),
    investigation_id text NOT NULL REFERENCES runtime.investigations(investigation_id),
    requested_action text NOT NULL CHECK (
        requested_action IN ('draft_issue', 'draft_experiment')
    ),
    approved boolean NOT NULL,
    reason text NOT NULL DEFAULT '',
    preview_hash text NOT NULL CHECK (length(preview_hash) = 64),
    artifact_id text REFERENCES runtime.mock_artifacts(artifact_id),
    decided_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((approved AND artifact_id IS NOT NULL) OR (NOT approved AND artifact_id IS NULL))
);

DO $role_setup$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'productpulse_workflow_writer') THEN
        CREATE ROLE productpulse_workflow_writer
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$role_setup$;

GRANT productpulse_workflow_writer TO CURRENT_USER;
GRANT CONNECT ON DATABASE productpulse_dev TO productpulse_workflow_writer;
GRANT USAGE ON SCHEMA runtime TO productpulse_workflow_writer;
GRANT SELECT ON runtime.investigations TO productpulse_workflow_writer;
GRANT SELECT, INSERT ON runtime.information_gaps TO productpulse_workflow_writer;
GRANT SELECT, INSERT ON runtime.follow_up_requests TO productpulse_workflow_writer;
GRANT SELECT, INSERT ON runtime.mock_artifacts TO productpulse_workflow_writer;
GRANT SELECT, INSERT ON runtime.approval_decisions TO productpulse_workflow_writer;
REVOKE ALL ON SCHEMA evaluation FROM productpulse_workflow_writer;
REVOKE ALL ON ALL TABLES IN SCHEMA evaluation FROM productpulse_workflow_writer;

COMMIT;
