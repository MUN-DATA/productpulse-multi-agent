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
    actual_share numeric;
    actual_delta numeric;
    actual_hitl boolean;
BEGIN
    SELECT count(*) INTO actual_count
    FROM runtime.investigations
    WHERE investigation_id = 'investigation:pp-g-004'
      AND requested_action = 'draft_issue'
      AND is_synthetic;
    IF actual_count <> 1 THEN
        RAISE EXCEPTION 'Expected one synthetic PP-G-004 draft_issue investigation';
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.product_events
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-004';
    IF actual_count <> 51450 THEN
        RAISE EXCEPTION 'Expected 51450 PP-G-004 events, found %', actual_count;
    END IF;

    SELECT metric_value INTO actual_share
    FROM runtime.behavior_observations
    WHERE observation_id = 'behavior:scope:004';
    IF actual_share <> 0.02000000 THEN
        RAISE EXCEPTION 'Expected a 2%% crash-affected share, found %', actual_share;
    END IF;

    SELECT delta_relative INTO actual_delta
    FROM runtime.behavior_observations
    WHERE observation_id = 'behavior:cohort:004';
    IF actual_delta <> -0.16666667 THEN
        RAISE EXCEPTION 'Expected reminder-disabled relative delta -0.16666667, found %', actual_delta;
    END IF;

    SELECT expected_hitl INTO actual_hitl
    FROM evaluation.golden_cases
    WHERE case_id = 'PP-G-004' AND case_version = '0.1';
    IF actual_hitl IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'PP-G-004 expected_hitl must be true';
    END IF;

    SELECT count(*) INTO actual_count
    FROM evaluation.golden_expected_evidence
    WHERE case_id = 'PP-G-004'
      AND case_version = '0.1'
      AND evidence_role = 'required';
    IF actual_count <> 5 THEN
        RAISE EXCEPTION 'Expected five required PP-G-004 evidence items, found %', actual_count;
    END IF;
END
$validation$;

SELECT 'PP-G-004 validation passed' AS result;

ROLLBACK;
