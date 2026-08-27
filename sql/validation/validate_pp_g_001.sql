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
    actual_relative_delta numeric;
    runtime_truth_column_count integer;
    public_has_evaluation_access boolean;
BEGIN
    SELECT count(*) INTO actual_count
    FROM runtime.investigations
    WHERE investigation_id = 'investigation:pp-g-001'
      AND requested_action = 'draft_experiment'
      AND is_synthetic;
    IF actual_count <> 1 THEN
        RAISE EXCEPTION 'Expected one synthetic PP-G-001 investigation, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.behavior_observations
    WHERE observation_id IN (
        'behavior:funnel:001',
        'behavior:segment:001',
        'behavior:counter:001'
    );
    IF actual_count <> 3 THEN
        RAISE EXCEPTION 'Expected three PP-G-001 behavior observations, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.product_events
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001';
    IF actual_count <> 81970 THEN
        RAISE EXCEPTION 'Expected 81970 PP-G-001 product events, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.behavior_analysis_specs
    WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001';
    IF actual_count <> 3 THEN
        RAISE EXCEPTION 'Expected three PP-G-001 behavior specs, found %', actual_count;
    END IF;

    SELECT delta_relative INTO actual_relative_delta
    FROM runtime.behavior_observations
    WHERE observation_id = 'behavior:segment:001';
    IF actual_relative_delta <> -0.12000000 THEN
        RAISE EXCEPTION 'Expected a -12%% relative segment delta, found %', actual_relative_delta;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.feedback_items
    WHERE dedup_group = 'feedback:theme:001';
    IF actual_count <> 4 THEN
        RAISE EXCEPTION 'Expected four traceable invalid-phone reports, found %', actual_count;
    END IF;

    SELECT count(*) INTO actual_count
    FROM runtime.change_records
    WHERE change_id = 'change:flag:001'
      AND module = 'signup.phone_formatter'
      AND effective_at = '2026-06-10 00:00:00+00'::timestamptz;
    IF actual_count <> 1 THEN
        RAISE EXCEPTION 'Expected the formatter flag aligned with the anomaly start';
    END IF;

    SELECT count(*) INTO actual_count
    FROM evaluation.golden_expected_evidence
    WHERE case_id = 'PP-G-001'
      AND case_version = '0.1'
      AND evidence_role = 'required';
    IF actual_count <> 4 THEN
        RAISE EXCEPTION 'Expected four required evidence items, found %', actual_count;
    END IF;

    SELECT count(*) INTO runtime_truth_column_count
    FROM information_schema.columns
    WHERE table_schema = 'runtime'
      AND column_name IN (
          'gold_root_cause',
          'acceptable_hypotheses',
          'required_sources',
          'forbidden_sources',
          'gold_conflicts',
          'expected_hitl',
          'evaluator_notes'
      );
    IF runtime_truth_column_count <> 0 THEN
        RAISE EXCEPTION 'Golden truth leaked into runtime schema (% forbidden columns)', runtime_truth_column_count;
    END IF;

    SELECT has_schema_privilege('public', 'evaluation', 'USAGE')
    INTO public_has_evaluation_access;
    IF public_has_evaluation_access THEN
        RAISE EXCEPTION 'PUBLIC must not have USAGE on the evaluation schema';
    END IF;
END
$validation$;

SELECT
    'PP-G-001 validation passed' AS result,
    (SELECT count(*) FROM runtime.behavior_observations
     WHERE observation_id LIKE 'behavior:%:001') AS behavior_records,
    (SELECT count(*) FROM runtime.product_events
     WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001') AS product_events,
    (SELECT count(*) FROM runtime.feedback_items
     WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001') AS feedback_records,
    (SELECT count(*) FROM runtime.change_records
     WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001') AS change_records,
    (SELECT count(*) FROM evaluation.golden_expected_evidence
     WHERE case_id = 'PP-G-001' AND case_version = '0.1') AS expected_evidence_records;

ROLLBACK;
