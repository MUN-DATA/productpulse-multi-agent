DO $validation$
DECLARE
    actual integer;
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Wrong database: %', current_database();
    END IF;

    SELECT count(*) INTO actual FROM runtime.investigations
    WHERE investigation_id BETWEEN 'investigation:pp-g-011' AND 'investigation:pp-g-020';
    IF actual <> 10 THEN RAISE EXCEPTION 'Expected 10 investigations, got %', actual; END IF;

    SELECT count(*) INTO actual FROM evaluation.golden_cases
    WHERE case_id BETWEEN 'PP-G-011' AND 'PP-G-020' AND case_version = '0.1';
    IF actual <> 10 THEN RAISE EXCEPTION 'Expected 10 Golden cases, got %', actual; END IF;

    SELECT count(*) INTO actual FROM runtime.behavior_analysis_specs
    WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';
    IF actual <> 19 THEN RAISE EXCEPTION 'Expected 19 behavior specs, got %', actual; END IF;

    SELECT count(*) INTO actual FROM runtime.product_events
    WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';
    IF actual <> 63530 THEN RAISE EXCEPTION 'Expected 63530 product events, got %', actual; END IF;

    SELECT count(*) INTO actual FROM evaluation.golden_expected_evidence
    WHERE case_id BETWEEN 'PP-G-011' AND 'PP-G-020' AND case_version = '0.1';
    IF actual <> 36 THEN RAISE EXCEPTION 'Expected 36 expected-evidence rows, got %', actual; END IF;

    SELECT count(*) INTO actual FROM evaluation.golden_cases
    WHERE case_id IN ('PP-G-011','PP-G-014','PP-G-018','PP-G-020')
      AND expected_hitl = false;
    IF actual <> 4 THEN RAISE EXCEPTION 'Read-only cases must all have HITL=false'; END IF;

    SELECT count(*) INTO actual FROM evaluation.golden_cases
    WHERE case_id = 'PP-G-014' AND forbidden_sources = ARRAY['feedback'];
    IF actual <> 1 THEN RAISE EXCEPTION 'PP-G-014 must forbid Feedback'; END IF;

    SELECT count(*) INTO actual FROM runtime.feedback_items
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-018'
      AND observed_at >= '2026-09-01';
    IF actual <> 0 THEN RAISE EXCEPTION 'PP-G-018 feedback must predate release'; END IF;

    RAISE NOTICE 'Phase 5 PP-G-011--020 validation passed';
END
$validation$;
