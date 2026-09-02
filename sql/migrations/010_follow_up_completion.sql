BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

GRANT UPDATE (status, resolved_at)
    ON runtime.information_gaps TO productpulse_workflow_writer;
GRANT UPDATE (status, completed_at)
    ON runtime.follow_up_requests TO productpulse_workflow_writer;

COMMIT;
