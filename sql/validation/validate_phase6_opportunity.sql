BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Wrong database: %', current_database();
    END IF;
    IF (SELECT count(*) FROM runtime.investigations WHERE task_kind = 'opportunity_discovery') <> 3 THEN
        RAISE EXCEPTION 'Expected three opportunity investigations';
    END IF;
    IF (SELECT count(*) FROM runtime.opportunity_candidates) < 4 THEN
        RAISE EXCEPTION 'Expected at least four opportunity candidates';
    END IF;
    IF (SELECT count(*) FROM evaluation.golden_opportunity_cases) <> 3 THEN
        RAISE EXCEPTION 'Expected three isolated opportunity truths';
    END IF;
    IF (SELECT count(*) FROM runtime.feedback_items WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%') <> 1575 THEN
        RAISE EXCEPTION 'Unexpected opportunity feedback count';
    END IF;
END
$database_guard$;

SET LOCAL ROLE productpulse_runtime_reader;
SELECT count(*) FROM runtime.opportunity_candidates;
DO $runtime_isolation$
BEGIN
    BEGIN
        PERFORM count(*) FROM evaluation.golden_opportunity_cases;
        RAISE EXCEPTION 'Runtime role unexpectedly read Golden opportunity truth';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
END
$runtime_isolation$;
RESET ROLE;

SET LOCAL ROLE productpulse_evaluator;
SELECT count(*) FROM evaluation.golden_opportunity_cases;
DO $evaluation_isolation$
BEGIN
    BEGIN
        PERFORM count(*) FROM runtime.opportunity_candidates;
        RAISE EXCEPTION 'Evaluator role unexpectedly read runtime candidates';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
END
$evaluation_isolation$;

ROLLBACK;
