DO $validation$
DECLARE
    actual integer;
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Wrong database for PP-H2 validation';
    END IF;

    SELECT count(*) INTO actual
    FROM runtime.investigations
    WHERE investigation_id LIKE 'investigation:pp-h2-%';
    IF actual <> 36 THEN RAISE EXCEPTION 'Expected 36 PP-H2 investigations, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM evaluation.golden_cases WHERE case_id LIKE 'PP-H2-%';
    IF actual <> 36 THEN RAISE EXCEPTION 'Expected 36 PP-H2 Golden cases, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM evaluation.holdout2_truth WHERE case_id LIKE 'PP-H2-%';
    IF actual <> 36 THEN RAISE EXCEPTION 'Expected 36 PP-H2 extended truths, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM runtime.behavior_analysis_specs
    WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
    IF actual <> 72 THEN RAISE EXCEPTION 'Expected 72 PP-H2 behavior specs, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM runtime.product_events
    WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
    IF actual <> 65904 THEN RAISE EXCEPTION 'Expected 65904 PP-H2 product events, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM runtime.feedback_items
    WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
    IF actual <> 72 THEN RAISE EXCEPTION 'Expected 72 PP-H2 feedback records, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM runtime.change_records
    WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
    IF actual <> 72 THEN RAISE EXCEPTION 'Expected 72 PP-H2 change records, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM evaluation.golden_acceptable_hypotheses WHERE case_id LIKE 'PP-H2-%';
    IF actual <> 108 THEN RAISE EXCEPTION 'Expected 108 PP-H2 acceptable hypotheses, got %', actual; END IF;

    SELECT count(*) INTO actual
    FROM evaluation.golden_expected_evidence WHERE case_id LIKE 'PP-H2-%';
    IF actual <> 216 THEN RAISE EXCEPTION 'Expected 216 PP-H2 evidence-role truths, got %', actual; END IF;

    IF EXISTS (
        SELECT 1
        FROM evaluation.golden_cases
        WHERE case_id LIKE 'PP-H2-%'
          AND required_sources <> ARRAY['behavior','feedback','change']::text[]
    ) THEN
        RAISE EXCEPTION 'Every PP-H2 case must require the three-source route';
    END IF;

    IF has_schema_privilege('productpulse_runtime_reader', 'evaluation', 'USAGE') THEN
        RAISE EXCEPTION 'Runtime reader must not access PP-H2 Golden truth';
    END IF;
    IF has_schema_privilege('productpulse_evaluator', 'runtime', 'USAGE') THEN
        RAISE EXCEPTION 'Evaluator must not be usable as a Runtime data source';
    END IF;

    RAISE NOTICE 'PP-H2 36-case snapshot validation passed';
END
$validation$;
