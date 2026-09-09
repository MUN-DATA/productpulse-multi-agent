BEGIN;

DO $checks$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Wrong database: %', current_database();
    END IF;
    IF (SELECT count(*) FROM runtime.release_risk_inputs) <> 3 THEN
        RAISE EXCEPTION 'Expected three release inputs';
    END IF;
    IF (SELECT count(*) FROM evaluation.golden_release_risk_cases) <> 3 THEN
        RAISE EXCEPTION 'Expected three release Golden cases';
    END IF;
    IF (SELECT count(*) FROM runtime.product_events WHERE data_snapshot_version = 'synthetic-v0.1-pp-l-003') <> 2140 THEN
        RAISE EXCEPTION 'Unexpected PP-L-003 event count';
    END IF;
END
$checks$;

SET LOCAL ROLE productpulse_runtime_reader;
SELECT count(*) FROM runtime.release_risk_inputs;
DO $runtime_isolation$
BEGIN
    BEGIN
        PERFORM count(*) FROM evaluation.golden_release_risk_cases;
        RAISE EXCEPTION 'Runtime role unexpectedly read release Golden truth';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$runtime_isolation$;
RESET ROLE;

SET LOCAL ROLE productpulse_evaluator;
SELECT count(*) FROM evaluation.golden_release_risk_cases;
DO $evaluation_isolation$
BEGIN
    BEGIN
        PERFORM count(*) FROM runtime.release_risk_inputs;
        RAISE EXCEPTION 'Evaluator role unexpectedly read release runtime data';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$evaluation_isolation$;
ROLLBACK;
