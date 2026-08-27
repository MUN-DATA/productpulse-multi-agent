BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

ALTER TABLE runtime.behavior_observations
    ADD COLUMN IF NOT EXISTS collected_at timestamptz;

ALTER TABLE runtime.change_records
    ADD COLUMN IF NOT EXISTS collected_at timestamptz;

UPDATE runtime.behavior_observations
SET collected_at = observed_end
WHERE collected_at IS NULL;

UPDATE runtime.change_records
SET collected_at = effective_at
WHERE collected_at IS NULL;

ALTER TABLE runtime.behavior_observations
    ALTER COLUMN collected_at SET NOT NULL;

ALTER TABLE runtime.change_records
    ALTER COLUMN collected_at SET NOT NULL;

ALTER TABLE runtime.behavior_observations
    ADD CONSTRAINT behavior_collected_after_observed_check
    CHECK (observed_end <= collected_at);

ALTER TABLE runtime.change_records
    ADD CONSTRAINT change_collected_after_effective_check
    CHECK (effective_at <= collected_at);

DO $role_setup$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'productpulse_runtime_reader') THEN
        CREATE ROLE productpulse_runtime_reader
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION;
    END IF;
END
$role_setup$;

GRANT productpulse_runtime_reader TO CURRENT_USER;
GRANT CONNECT ON DATABASE productpulse_dev TO productpulse_runtime_reader;
GRANT USAGE ON SCHEMA runtime TO productpulse_runtime_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA runtime TO productpulse_runtime_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA runtime
    GRANT SELECT ON TABLES TO productpulse_runtime_reader;

REVOKE ALL ON SCHEMA evaluation FROM productpulse_runtime_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA evaluation FROM productpulse_runtime_reader;

COMMIT;
