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
    WHERE investigation_id = 'investigation:pp-g-005';
    IF actual_action <> 'draft_experiment' THEN
        RAISE EXCEPTION 'PP-G-005 must request draft_experiment, found %', actual_action;
    END IF;

    SELECT expected_hitl INTO actual_hitl
    FROM evaluation.golden_cases
    WHERE case_id = 'PP-G-005' AND case_version = '0.1';
    IF actual_hitl IS DISTINCT FROM false THEN
        RAISE EXCEPTION 'PP-G-005 initial expected_hitl must be false';
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.product_events
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-005';
    IF actual_count <> 31460 THEN
        RAISE EXCEPTION 'Expected 31460 PP-G-005 events, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.change_records
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-005'
      AND exposure_rule ? 'exposure_join_available'
      AND exposure_rule ->> 'exposure_join_available' = 'false';
    IF actual_count <> 2 THEN
        RAISE EXCEPTION 'Expected both PP-G-005 changes to declare missing exposure joins';
    END IF;
END
$validation$;

SELECT 'PP-G-005 validation passed' AS result;

ROLLBACK;
