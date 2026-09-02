DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse validation on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DO $validation$
DECLARE
    missing_tables integer;
BEGIN
    SELECT count(*)
    INTO missing_tables
    FROM unnest(ARRAY[
        'checkpoint_migrations',
        'checkpoints',
        'checkpoint_blobs',
        'checkpoint_writes'
    ]) AS expected(table_name)
    WHERE to_regclass('runtime_checkpoint.' || expected.table_name) IS NULL;

    IF missing_tables <> 0 THEN
        RAISE EXCEPTION 'Missing % LangGraph checkpoint table(s)', missing_tables;
    END IF;

    IF has_schema_privilege('productpulse_checkpoint_writer', 'runtime', 'USAGE') THEN
        RAISE EXCEPTION 'Checkpoint writer must not access runtime schema';
    END IF;

    IF has_schema_privilege('productpulse_checkpoint_writer', 'evaluation', 'USAGE') THEN
        RAISE EXCEPTION 'Checkpoint writer must not access evaluation schema';
    END IF;

    IF NOT has_schema_privilege(
        'productpulse_checkpoint_writer', 'runtime_checkpoint', 'USAGE'
    ) THEN
        RAISE EXCEPTION 'Checkpoint writer cannot use runtime_checkpoint schema';
    END IF;
END
$validation$;

SELECT
    current_database() AS database_name,
    count(*) AS checkpoint_table_count
FROM information_schema.tables
WHERE table_schema = 'runtime_checkpoint';
