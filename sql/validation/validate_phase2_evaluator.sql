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
    IF NOT has_schema_privilege('productpulse_evaluator', 'evaluation', 'USAGE') THEN
        RAISE EXCEPTION 'Evaluator must have evaluation schema usage';
    END IF;
    IF NOT has_table_privilege(
        'productpulse_evaluator', 'evaluation.golden_cases', 'SELECT'
    ) THEN
        RAISE EXCEPTION 'Evaluator must read golden cases';
    END IF;
    IF has_schema_privilege('productpulse_evaluator', 'runtime', 'USAGE') THEN
        RAISE EXCEPTION 'Evaluator must not use the runtime schema';
    END IF;
    IF has_table_privilege(
        'productpulse_runtime_reader', 'evaluation.golden_cases', 'SELECT'
    ) THEN
        RAISE EXCEPTION 'Runtime reader must not read golden cases';
    END IF;
END
$privilege_validation$;

SET LOCAL ROLE productpulse_evaluator;

DO $golden_count$
DECLARE
    actual_count integer;
BEGIN
    SELECT count(*) INTO actual_count
    FROM evaluation.golden_cases;
    IF actual_count <> 20 THEN
        RAISE EXCEPTION 'Expected twenty Golden Cases, found %', actual_count;
    END IF;
END
$golden_count$;

DO $source_contract$
DECLARE
    invalid_count integer;
BEGIN
    SELECT count(*) INTO invalid_count
    FROM evaluation.golden_cases
    WHERE NOT required_sources <@ ARRAY['behavior', 'feedback', 'change']::text[]
       OR NOT optional_sources <@ ARRAY['behavior', 'feedback', 'change']::text[]
       OR NOT forbidden_sources <@ ARRAY['behavior', 'feedback', 'change']::text[];
    IF invalid_count <> 0 THEN
        RAISE EXCEPTION 'Golden Cases contain % unknown source contracts', invalid_count;
    END IF;
END
$source_contract$;

RESET ROLE;

SELECT 'Phase 2 evaluator privilege validation passed' AS result;

ROLLBACK;
