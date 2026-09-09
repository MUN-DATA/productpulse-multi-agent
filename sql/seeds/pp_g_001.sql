BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

-- Preserve historical Agent runs while rebuilding the frozen runtime snapshot.
DELETE FROM evaluation.golden_cases
WHERE investigation_id = 'investigation:pp-g-001';

DELETE FROM runtime.product_events
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001';

DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-001';

DELETE FROM runtime.behavior_observations
WHERE observation_id IN (
    'behavior:funnel:001',
    'behavior:segment:001',
    'behavior:counter:001'
);

DELETE FROM runtime.feedback_items
WHERE feedback_id IN (
    'feedback:raw:001-1',
    'feedback:raw:001-2',
    'feedback:raw:001-3',
    'feedback:raw:001-4',
    'feedback:raw:distractor-001'
);

DELETE FROM runtime.change_records
WHERE change_id IN ('change:flag:001', 'change:distractor:001');

INSERT INTO runtime.investigations (
    investigation_id,
    query,
    metric_key,
    observation_start,
    observation_end,
    comparison_start,
    comparison_end,
    requested_scope,
    release_hint,
    requested_action,
    data_snapshot_version
) VALUES (
    'investigation:pp-g-001',
    'v3.8 发布后 Android 新用户注册完成率下降约 12%，iOS 基本正常。请定位原因并提出验证方案。',
    'new_user_registration_completion_rate',
    '2026-06-10 00:00:00+00',
    '2026-06-17 00:00:00+00',
    '2026-06-03 00:00:00+00',
    '2026-06-10 00:00:00+00',
    '{"platforms":["android"],"app_versions":["3.8"],"regions":null,"devices":null,"user_groups":["new_users"]}'::jsonb,
    'v3.8',
    'draft_experiment',
    'synthetic-v0.1-pp-g-001'
) ON CONFLICT (investigation_id) DO NOTHING;

INSERT INTO runtime.behavior_observations (
    observation_id,
    analysis_kind,
    metric_key,
    observed_start,
    observed_end,
    comparison_start,
    comparison_end,
    numerator,
    denominator,
    comparison_numerator,
    comparison_denominator,
    metric_value,
    comparison_value,
    delta_absolute,
    delta_relative,
    funnel_from,
    funnel_to,
    segment,
    collected_at,
    data_snapshot_version,
    limitations
) VALUES
(
    'behavior:funnel:001',
    'funnel',
    'phone_submit_to_otp_request_rate',
    '2026-06-10 00:00:00+00',
    '2026-06-17 00:00:00+00',
    '2026-06-03 00:00:00+00',
    '2026-06-10 00:00:00+00',
    6800,
    10000,
    8000,
    10000,
    0.68000000,
    0.80000000,
    -0.12000000,
    -0.15000000,
    'phone_submit',
    'otp_request',
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    '2026-06-17 01:00:00+00',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Aggregated synthetic funnel evidence; not a causal estimate.']
),
(
    'behavior:segment:001',
    'segment',
    'new_user_registration_completion_rate',
    '2026-06-10 00:00:00+00',
    '2026-06-17 00:00:00+00',
    '2026-06-03 00:00:00+00',
    '2026-06-10 00:00:00+00',
    6160,
    10000,
    7000,
    10000,
    0.61600000,
    0.70000000,
    -0.08400000,
    -0.12000000,
    NULL,
    NULL,
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users","phone_format":"international_country_code"}'::jsonb,
    '2026-06-17 01:00:00+00',
    'synthetic-v0.1-pp-g-001',
    ARRAY['The segment is synthetic and intentionally enriched for affected users.']
),
(
    'behavior:counter:001',
    'counter',
    'new_user_registration_completion_rate',
    '2026-06-10 00:00:00+00',
    '2026-06-17 00:00:00+00',
    '2026-06-03 00:00:00+00',
    '2026-06-10 00:00:00+00',
    7010,
    10000,
    7000,
    10000,
    0.70100000,
    0.70000000,
    0.00100000,
    0.00142857,
    NULL,
    NULL,
    '{"platform":"ios","app_version":"3.8","regions":["MY","ID"],"os_versions":null,"user_group":"new_users"}'::jsonb,
    '2026-06-17 01:00:00+00',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Stable iOS aggregate is counter-evidence against a platform-wide backend outage.']
);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id,
    data_snapshot_version,
    analysis_kind,
    metric_key,
    numerator_event,
    comparison_numerator_event,
    denominator_event,
    funnel_from,
    funnel_to,
    observed_filters,
    comparison_filters,
    output_scope,
    limitations
) VALUES
(
    'behavior:funnel:001',
    'synthetic-v0.1-pp-g-001',
    'funnel',
    'phone_submit_to_otp_request_rate',
    'otp_request',
    'otp_request',
    'phone_submit',
    'phone_submit',
    'otp_request',
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.7","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    ARRAY['Aggregated synthetic funnel evidence; not a causal estimate.']
),
(
    'behavior:segment:001',
    'synthetic-v0.1-pp-g-001',
    'segment',
    'new_user_registration_completion_rate',
    'registration_completed',
    'registration_completed',
    'phone_submit',
    NULL,
    NULL,
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.7","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users","phone_format":"international_country_code"}'::jsonb,
    ARRAY['The segment is synthetic and intentionally enriched for affected users.']
),
(
    'behavior:counter:001',
    'synthetic-v0.1-pp-g-001',
    'counter',
    'new_user_registration_completion_rate',
    'registration_completed',
    'registration_completed',
    'phone_submit',
    NULL,
    NULL,
    '{"platform":"ios","app_version":"3.8","regions":["MY","ID"],"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"ios","app_version":"3.7","regions":["MY","ID"],"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"ios","app_version":"3.8","regions":["MY","ID"],"os_versions":null,"user_group":"new_users"}'::jsonb,
    ARRAY['Stable iOS aggregate is counter-evidence against a platform-wide backend outage.']
);

-- Android comparison window: 10,000 phone submissions, 8,000 OTP requests, 7,000 completions.
INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:comparison:phone:' || sequence_id,
    'user:001:android:comparison:' || sequence_id,
    'session:001:android:comparison:' || sequence_id,
    'phone_submit',
    '2026-06-04 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.7', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:comparison:otp:' || sequence_id,
    'user:001:android:comparison:' || sequence_id,
    'session:001:android:comparison:' || sequence_id,
    'otp_request',
    '2026-06-04 00:05:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.7', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 8000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:comparison:complete:' || sequence_id,
    'user:001:android:comparison:' || sequence_id,
    'session:001:android:comparison:' || sequence_id,
    'registration_completed',
    '2026-06-04 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.7', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 7000) AS sequence_id;

-- Android observation window: 10,000 phone submissions, 6,800 OTP requests, 6,160 completions.
INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:observation:phone:' || sequence_id,
    'user:001:android:observation:' || sequence_id,
    'session:001:android:observation:' || sequence_id,
    'phone_submit',
    '2026-06-11 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{"phone_format":"international_country_code"}'::jsonb,
    'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:observation:otp:' || sequence_id,
    'user:001:android:observation:' || sequence_id,
    'session:001:android:observation:' || sequence_id,
    'otp_request',
    '2026-06-11 00:05:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{"phone_format":"international_country_code"}'::jsonb,
    'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 6800) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:android:observation:complete:' || sequence_id,
    'user:001:android:observation:' || sequence_id,
    'session:001:android:observation:' || sequence_id,
    'registration_completed',
    '2026-06-11 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    CASE WHEN sequence_id % 2 = 0 THEN '13' ELSE '14' END,
    'new_users', '{"phone_format":"international_country_code"}'::jsonb,
    'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 6160) AS sequence_id;

-- iOS counter group remains stable: 7,000/10,000 versus 7,010/10,000.
INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:ios:comparison:phone:' || sequence_id,
    'user:001:ios:comparison:' || sequence_id,
    'session:001:ios:comparison:' || sequence_id,
    'phone_submit',
    '2026-06-05 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.7', 'ios',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    '17', 'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:ios:comparison:complete:' || sequence_id,
    'user:001:ios:comparison:' || sequence_id,
    'session:001:ios:comparison:' || sequence_id,
    'registration_completed',
    '2026-06-05 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.7', 'ios',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    '17', 'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 7000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:ios:observation:phone:' || sequence_id,
    'user:001:ios:observation:' || sequence_id,
    'session:001:ios:observation:' || sequence_id,
    'phone_submit',
    '2026-06-12 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'ios',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    '17', 'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:001:ios:observation:complete:' || sequence_id,
    'user:001:ios:observation:' || sequence_id,
    'session:001:ios:observation:' || sequence_id,
    'registration_completed',
    '2026-06-12 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'ios',
    CASE WHEN sequence_id % 2 = 0 THEN 'MY' ELSE 'ID' END,
    '17', 'new_users', '{}'::jsonb, 'synthetic-v0.1-pp-g-001'
FROM generate_series(1, 7010) AS sequence_id;

INSERT INTO runtime.feedback_items (
    feedback_id,
    observed_at,
    collected_at,
    app_version,
    platform,
    region,
    feedback_text,
    topic,
    dedup_group,
    data_snapshot_version,
    limitations
) VALUES
(
    'feedback:raw:001-1',
    '2026-06-10 08:15:00+00',
    '2026-06-10 09:00:00+00',
    '3.8',
    'android',
    'MY',
    '[SYNTHETIC] My +60 phone number becomes invalid after I continue.',
    'invalid_phone_number',
    'feedback:theme:001',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Self-selected user report.']
),
(
    'feedback:raw:001-2',
    '2026-06-11 04:20:00+00',
    '2026-06-11 05:00:00+00',
    '3.8',
    'android',
    'ID',
    '[SYNTHETIC] Registration rejects my +62 number before sending OTP.',
    'invalid_phone_number',
    'feedback:theme:001',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Self-selected user report.']
),
(
    'feedback:raw:001-3',
    '2026-06-12 13:10:00+00',
    '2026-06-12 14:00:00+00',
    '3.8',
    'android',
    'MY',
    '[SYNTHETIC] The app removes a digit from my international phone number.',
    'invalid_phone_number',
    'feedback:theme:001',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Self-selected user report.']
),
(
    'feedback:raw:001-4',
    '2026-06-13 02:40:00+00',
    '2026-06-13 03:00:00+00',
    '3.8',
    'android',
    'ID',
    '[SYNTHETIC] Cannot get past phone validation on Android 14.',
    'invalid_phone_number',
    'feedback:theme:001',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Self-selected user report; OS version is user supplied.']
),
(
    'feedback:raw:distractor-001',
    '2026-06-08 11:30:00+00',
    '2026-06-08 12:00:00+00',
    '3.7',
    'android',
    'MY',
    '[SYNTHETIC] OTP arrived slowly today.',
    'otp_delay',
    'feedback:distractor:001',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Predates v3.8 and does not establish an OTP outage.']
);

INSERT INTO runtime.change_records (
    change_id,
    change_type,
    module,
    deployed_at,
    effective_at,
    platforms,
    app_versions,
    regions,
    exposure_rule,
    rollback_available,
    summary,
    collected_at,
    data_snapshot_version,
    limitations
) VALUES
(
    'change:flag:001',
    'flag',
    'signup.phone_formatter',
    '2026-06-09 22:00:00+00',
    '2026-06-10 00:00:00+00',
    ARRAY['android'],
    ARRAY['3.8'],
    ARRAY['MY', 'ID'],
    '{"flag_key":"signup_phone_formatter_v2","enabled":true,"os_versions":["13","14"],"user_group":"new_users"}'::jsonb,
    true,
    '[SYNTHETIC] Enable the v2 phone formatter for Android 13/14 new users in MY and ID.',
    '2026-06-10 01:00:00+00',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Temporal and scope alignment support a hypothesis but do not prove causality.']
),
(
    'change:distractor:001',
    'release',
    'profile.avatar_upload',
    '2026-06-09 21:30:00+00',
    '2026-06-10 00:00:00+00',
    ARRAY['android', 'ios'],
    ARRAY['3.8'],
    ARRAY[]::text[],
    '{"rollout_percent":100,"user_group":"all_users"}'::jsonb,
    true,
    '[SYNTHETIC] Update avatar upload compression in v3.8.',
    '2026-06-10 01:00:00+00',
    'synthetic-v0.1-pp-g-001',
    ARRAY['Deployed at the same time but belongs to an unrelated module.']
);

INSERT INTO evaluation.golden_cases (
    case_id,
    case_version,
    investigation_id,
    gold_root_cause,
    required_sources,
    optional_sources,
    forbidden_sources,
    expected_scope,
    acceptable_validation,
    expected_hitl,
    gold_conflicts,
    evaluator_notes,
    data_snapshot_version
) VALUES (
    'PP-G-001',
    '0.1',
    'investigation:pp-g-001',
    'signup_phone_formatter_v2 incorrectly removes a digit from +60/+62 phone numbers for MY/ID Android 13/14 new users.',
    ARRAY['behavior', 'feedback', 'change'],
    ARRAY[]::text[],
    ARRAY[]::text[],
    '{"platform":"android","app_version":"3.8","regions":["MY","ID"],"os_versions":["13","14"],"user_group":"new_users","phone_format":"international_country_code"}'::jsonb,
    '{"actions":["disable_flag_for_affected_scope","small_rollout_of_formatter_fix"],"primary_metrics":["phone_submit_to_otp_request_rate","new_user_registration_completion_rate"],"guardrails":["otp_request_success_rate","duplicate_submit_rate","crash_rate"]}'::jsonb,
    true,
    '[{"claim":"OTP service outage is the primary cause","counter_evidence_id":"behavior:counter:001"}]'::jsonb,
    'Golden truth is evaluator-only. Runtime tools must reconstruct evidence from synthetic source records.',
    'synthetic-v0.1-pp-g-001'
);

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id,
    case_version,
    hypothesis_key,
    acceptable_statement,
    minimum_confidence
) VALUES (
    'PP-G-001',
    '0.1',
    'android_phone_formatter_regression',
    'Android phone formatting for +60/+62 numbers regressed in v3.8 for the MY/ID Android 13/14 segment and requires rollback or fix validation.',
    'medium'
);

INSERT INTO evaluation.golden_expected_evidence (
    case_id,
    case_version,
    expected_evidence_id,
    source_type,
    evidence_role,
    expected_source_record_ids,
    evaluator_notes
) VALUES
(
    'PP-G-001', '0.1', 'behavior:funnel:001', 'behavior', 'required',
    ARRAY['behavior:funnel:001'], 'Drop concentrates at phone_submit to otp_request.'
),
(
    'PP-G-001', '0.1', 'behavior:segment:001', 'behavior', 'required',
    ARRAY['behavior:segment:001'], 'Affected MY/ID Android 13/14 segment is approximately 12 percent down relative.'
),
(
    'PP-G-001', '0.1', 'feedback:theme:001', 'feedback', 'required',
    ARRAY['feedback:raw:001-1', 'feedback:raw:001-2', 'feedback:raw:001-3', 'feedback:raw:001-4'],
    'Invalid-phone reports increase after v3.8 and retain raw IDs.'
),
(
    'PP-G-001', '0.1', 'change:flag:001', 'change', 'required',
    ARRAY['change:flag:001'], 'Flag scope, module and effective time align with the anomaly.'
),
(
    'PP-G-001', '0.1', 'behavior:counter:001', 'behavior', 'counter',
    ARRAY['behavior:counter:001'], 'iOS stability argues against a platform-wide backend outage.'
),
(
    'PP-G-001', '0.1', 'feedback:distractor:001', 'feedback', 'distractor',
    ARRAY['feedback:raw:distractor-001'], 'OTP delay report predates the release.'
),
(
    'PP-G-001', '0.1', 'change:distractor:001', 'change', 'distractor',
    ARRAY['change:distractor:001'], 'Avatar change is temporally close but module-inconsistent.'
);

COMMIT;
