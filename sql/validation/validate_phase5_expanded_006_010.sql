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
BEGIN
    SELECT count(*) INTO actual_count
    FROM runtime.investigations
    WHERE investigation_id BETWEEN 'investigation:pp-g-006' AND 'investigation:pp-g-010';
    IF actual_count <> 5 THEN
        RAISE EXCEPTION 'Expected five Phase 5 expanded investigations, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM evaluation.golden_cases
    WHERE case_id BETWEEN 'PP-G-006' AND 'PP-G-010';
    IF actual_count <> 5 THEN
        RAISE EXCEPTION 'Expected five Phase 5 expanded Golden Cases, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.product_events
    WHERE data_snapshot_version IN (
        'synthetic-v0.1-pp-g-006', 'synthetic-v0.1-pp-g-007',
        'synthetic-v0.1-pp-g-008', 'synthetic-v0.1-pp-g-009',
        'synthetic-v0.1-pp-g-010'
    );
    IF actual_count <> 42010 THEN
        RAISE EXCEPTION 'Expected 42010 expanded synthetic events, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM evaluation.golden_cases
    WHERE case_id IN ('PP-G-008', 'PP-G-010')
      AND expected_hitl = false;
    IF actual_count <> 2 THEN
        RAISE EXCEPTION 'Measurement and insufficient-evidence cases must not trigger HITL';
    END IF;

    SELECT count(*) INTO actual_count
    FROM evaluation.golden_cases
    WHERE case_id = 'PP-G-008'
      AND forbidden_sources = ARRAY['feedback']::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION 'PP-G-008 must forbid mechanical Feedback retrieval';
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.change_records
    WHERE change_id IN ('change:ranking:010', 'change:campaign:010')
      AND exposure_rule::text LIKE '%false%';
    IF actual_count <> 2 THEN
        RAISE EXCEPTION 'PP-G-010 must preserve both missing exposure joins';
    END IF;
END
$validation$;

SELECT 'PP-G-006 through PP-G-010 validation passed' AS result;

ROLLBACK;
