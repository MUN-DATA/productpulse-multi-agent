BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse validation on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DO $validation$
DECLARE
    actual_count integer;
    actual_action text;
    actual_hitl boolean;
BEGIN
    SELECT requested_action INTO actual_action
    FROM runtime.investigations
    WHERE investigation_id = 'investigation:pp-g-003';
    IF actual_action <> 'diagnose_only' THEN
        RAISE EXCEPTION 'PP-G-003 must remain diagnose_only, found %', actual_action;
    END IF;

    SELECT expected_hitl INTO actual_hitl
    FROM evaluation.golden_cases
    WHERE case_id = 'PP-G-003' AND case_version = '0.1';
    IF actual_hitl IS DISTINCT FROM false THEN
        RAISE EXCEPTION 'PP-G-003 expected_hitl must be false';
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.product_events
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-003';
    IF actual_count <> 48400 THEN
        RAISE EXCEPTION 'Expected 48400 PP-G-003 events, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.behavior_analysis_specs
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-003'
      AND numerator_event <> comparison_numerator_event;
    IF actual_count <> 1 THEN
        RAISE EXCEPTION 'Expected one PP-G-003 event-alias analysis spec, found %', actual_count;
    END IF;
END
$validation$;

SELECT 'PP-G-003 validation passed' AS result;

ROLLBACK;
