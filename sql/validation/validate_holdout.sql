DO $validation$
DECLARE actual integer;
BEGIN
    IF current_database() <> 'productpulse_dev' THEN RAISE EXCEPTION 'Wrong database'; END IF;
    SELECT count(*) INTO actual FROM runtime.investigations WHERE investigation_id BETWEEN 'investigation:pp-h-001' AND 'investigation:pp-h-008';
    IF actual <> 8 THEN RAISE EXCEPTION 'Expected 8 holdout investigations, got %', actual; END IF;
    SELECT count(*) INTO actual FROM evaluation.golden_cases WHERE case_id BETWEEN 'PP-H-001' AND 'PP-H-008';
    IF actual <> 8 THEN RAISE EXCEPTION 'Expected 8 holdout Golden cases, got %', actual; END IF;
    SELECT count(*) INTO actual FROM runtime.behavior_analysis_specs WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
    IF actual <> 16 THEN RAISE EXCEPTION 'Expected 16 holdout behavior specs, got %', actual; END IF;
    SELECT count(*) INTO actual FROM runtime.product_events WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
    IF actual <> 5604 THEN RAISE EXCEPTION 'Expected 5604 holdout events, got %', actual; END IF;
    SELECT count(*) INTO actual FROM evaluation.golden_expected_evidence WHERE case_id BETWEEN 'PP-H-001' AND 'PP-H-008';
    IF actual <> 31 THEN RAISE EXCEPTION 'Expected 31 holdout evidence expectations, got %', actual; END IF;
    IF has_schema_privilege('productpulse_runtime_reader','evaluation','USAGE') THEN
        RAISE EXCEPTION 'Runtime reader must not access holdout truth';
    END IF;
    RAISE NOTICE 'Holdout PP-H-001--008 validation passed';
END
$validation$;
