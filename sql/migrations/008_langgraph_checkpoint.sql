BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

CREATE SCHEMA IF NOT EXISTS runtime_checkpoint;

DO $role_setup$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'productpulse_checkpoint_writer'
    ) THEN
        CREATE ROLE productpulse_checkpoint_writer
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION;
    END IF;
END
$role_setup$;

GRANT productpulse_checkpoint_writer TO CURRENT_USER;
GRANT CONNECT ON DATABASE productpulse_dev TO productpulse_checkpoint_writer;
GRANT USAGE, CREATE ON SCHEMA runtime_checkpoint TO productpulse_checkpoint_writer;

REVOKE ALL ON SCHEMA runtime FROM productpulse_checkpoint_writer;
REVOKE ALL ON ALL TABLES IN SCHEMA runtime FROM productpulse_checkpoint_writer;
REVOKE ALL ON SCHEMA evaluation FROM productpulse_checkpoint_writer;
REVOKE ALL ON ALL TABLES IN SCHEMA evaluation FROM productpulse_checkpoint_writer;

REVOKE ALL ON SCHEMA runtime_checkpoint FROM PUBLIC;

COMMENT ON SCHEMA runtime_checkpoint IS
    'Durable LangGraph state only; isolated from runtime evidence and Golden truth.';

COMMIT;
