BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DO $role_setup$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'productpulse_evaluator') THEN
        CREATE ROLE productpulse_evaluator
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION;
    END IF;
END
$role_setup$;

GRANT productpulse_evaluator TO CURRENT_USER;
GRANT CONNECT ON DATABASE productpulse_dev TO productpulse_evaluator;
GRANT USAGE ON SCHEMA evaluation TO productpulse_evaluator;
GRANT SELECT ON evaluation.golden_cases TO productpulse_evaluator;
GRANT SELECT ON evaluation.golden_acceptable_hypotheses TO productpulse_evaluator;
GRANT SELECT ON evaluation.golden_expected_evidence TO productpulse_evaluator;
REVOKE ALL ON SCHEMA runtime FROM productpulse_evaluator;
REVOKE ALL ON ALL TABLES IN SCHEMA runtime FROM productpulse_evaluator;

COMMIT;
