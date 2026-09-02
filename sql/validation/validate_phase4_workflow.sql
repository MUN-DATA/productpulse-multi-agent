DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse validation on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DO $validation$
BEGIN
    IF to_regclass('runtime.mock_artifacts') IS NULL
       OR to_regclass('runtime.approval_decisions') IS NULL THEN
        RAISE EXCEPTION 'Phase 4 workflow tables are missing';
    END IF;
    IF has_schema_privilege('productpulse_workflow_writer', 'evaluation', 'USAGE') THEN
        RAISE EXCEPTION 'Workflow writer must not access Golden truth';
    END IF;
    IF has_table_privilege(
        'productpulse_workflow_writer', 'runtime.product_events', 'INSERT'
    ) THEN
        RAISE EXCEPTION 'Workflow writer must not modify source behavior events';
    END IF;
END
$validation$;

SELECT current_database() AS database_name, 'phase4 workflow permissions valid' AS result;
