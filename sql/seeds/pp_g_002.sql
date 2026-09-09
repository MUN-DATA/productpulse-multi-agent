BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id = 'investigation:pp-g-002';

DELETE FROM runtime.product_events
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-002';

DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-002';

DELETE FROM runtime.behavior_observations
WHERE observation_id IN (
    'behavior:funnel:002', 'behavior:segment:002', 'behavior:counter:002'
);

DELETE FROM runtime.feedback_items
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-002';

DELETE FROM runtime.change_records
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-002';

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES (
    'investigation:pp-g-002',
    'v5.2 发布后 Android 结账完成率下降，Samsung 设备最明显，支付页访问量正常。调查原因并给出验证动作。',
    'checkout_completion_rate',
    '2026-07-16 00:00:00+00', '2026-07-23 00:00:00+00',
    '2026-07-09 00:00:00+00', '2026-07-16 00:00:00+00',
    '{"platforms":["android"],"app_versions":["5.2"],"regions":null,"devices":["samsung"],"user_groups":["3ds"]}'::jsonb,
    'v5.2', 'draft_issue', 'synthetic-v0.1-pp-g-002'
) ON CONFLICT (investigation_id) DO NOTHING;

INSERT INTO runtime.behavior_observations (
    observation_id, analysis_kind, metric_key,
    observed_start, observed_end, comparison_start, comparison_end,
    numerator, denominator, comparison_numerator, comparison_denominator,
    metric_value, comparison_value, delta_absolute, delta_relative,
    funnel_from, funnel_to, segment, collected_at,
    data_snapshot_version, limitations
) VALUES
(
    'behavior:funnel:002', 'funnel', 'three_ds_return_to_order_confirm_rate',
    '2026-07-16 00:00:00+00', '2026-07-23 00:00:00+00',
    '2026-07-09 00:00:00+00', '2026-07-16 00:00:00+00',
    7500, 10000, 9000, 10000,
    0.75000000, 0.90000000, -0.15000000, -0.16666667,
    'three_ds_return', 'order_confirmed',
    '{"platform":"android","app_version":"5.2","regions":null,"devices":null,"user_group":"all_3ds"}'::jsonb,
    '2026-07-23 01:00:00+00', 'synthetic-v0.1-pp-g-002',
    ARRAY['Synthetic all-3DS cohort; payment authorization is measured separately.']
),
(
    'behavior:segment:002', 'segment', 'three_ds_return_to_order_confirm_rate',
    '2026-07-16 00:00:00+00', '2026-07-23 00:00:00+00',
    '2026-07-09 00:00:00+00', '2026-07-16 00:00:00+00',
    2600, 4000, 3600, 4000,
    0.65000000, 0.90000000, -0.25000000, -0.27777778,
    NULL, NULL,
    '{"platform":"android","app_version":"5.2","regions":null,"devices":["samsung"],"user_group":"samsung_3ds"}'::jsonb,
    '2026-07-23 01:00:00+00', 'synthetic-v0.1-pp-g-002',
    ARRAY['Device family is represented by a synthetic cohort label in the event seed.']
),
(
    'behavior:counter:002', 'counter', 'payment_authorization_success_rate',
    '2026-07-16 00:00:00+00', '2026-07-23 00:00:00+00',
    '2026-07-09 00:00:00+00', '2026-07-16 00:00:00+00',
    8550, 9000, 8550, 9000,
    0.95000000, 0.95000000, 0.00000000, 0.00000000,
    NULL, NULL,
    '{"platform":"android","app_version":"5.2","regions":null,"devices":null,"user_group":"gateway_attempts"}'::jsonb,
    '2026-07-23 01:00:00+00', 'synthetic-v0.1-pp-g-002',
    ARRAY['Stable authorization does not by itself prove the app callback is healthy.']
);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
) VALUES
(
    'behavior:funnel:002', 'synthetic-v0.1-pp-g-002', 'funnel',
    'three_ds_return_to_order_confirm_rate',
    'order_confirmed', 'order_confirmed', 'three_ds_return',
    'three_ds_return', 'order_confirmed',
    '{"platform":"android","app_version":"5.2","regions":null,"os_versions":null,"user_group":"all_3ds"}'::jsonb,
    '{"platform":"android","app_version":"5.1","regions":null,"os_versions":null,"user_group":"all_3ds"}'::jsonb,
    '{"platform":"android","app_version":"5.2","regions":null,"devices":null,"user_group":"all_3ds"}'::jsonb,
    ARRAY['Synthetic all-3DS cohort; payment authorization is measured separately.']
),
(
    'behavior:segment:002', 'synthetic-v0.1-pp-g-002', 'segment',
    'three_ds_return_to_order_confirm_rate',
    'order_confirmed', 'order_confirmed', 'three_ds_return',
    NULL, NULL,
    '{"platform":"android","app_version":"5.2","regions":null,"os_versions":null,"user_group":"samsung_3ds"}'::jsonb,
    '{"platform":"android","app_version":"5.1","regions":null,"os_versions":null,"user_group":"samsung_3ds"}'::jsonb,
    '{"platform":"android","app_version":"5.2","regions":null,"devices":["samsung"],"user_group":"samsung_3ds"}'::jsonb,
    ARRAY['Device family is represented by a synthetic cohort label in the event seed.']
),
(
    'behavior:counter:002', 'synthetic-v0.1-pp-g-002', 'counter',
    'payment_authorization_success_rate',
    'payment_authorized', 'payment_authorized', 'payment_attempted',
    NULL, NULL,
    '{"platform":"android","app_version":"5.2","regions":null,"os_versions":null,"user_group":"gateway_attempts"}'::jsonb,
    '{"platform":"android","app_version":"5.1","regions":null,"os_versions":null,"user_group":"gateway_attempts"}'::jsonb,
    '{"platform":"android","app_version":"5.2","regions":null,"devices":null,"user_group":"gateway_attempts"}'::jsonb,
    ARRAY['Stable authorization does not by itself prove the app callback is healthy.']
);

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:002:' || phase || ':' || cohort_key || ':' || event_name || ':' || sequence_id,
    'user:002:' || phase || ':' || cohort_key || ':' || sequence_id,
    'session:002:' || phase || ':' || cohort_key || ':' || sequence_id,
    event_name,
    period_start + offset_minutes * interval '1 minute' + (sequence_id % 86400) * interval '1 second',
    app_version, 'android', 'MY', '14', user_group,
    jsonb_build_object('synthetic_device_family', device_family),
    'synthetic-v0.1-pp-g-002'
FROM (
    VALUES
        ('comparison', 'funnel', 'three_ds_return', 10000, '2026-07-10 00:00:00+00'::timestamptz, 0, '5.1', 'all_3ds', 'mixed'),
        ('comparison', 'funnel', 'order_confirmed', 9000, '2026-07-10 00:00:00+00'::timestamptz, 10, '5.1', 'all_3ds', 'mixed'),
        ('observation', 'funnel', 'three_ds_return', 10000, '2026-07-17 00:00:00+00'::timestamptz, 0, '5.2', 'all_3ds', 'mixed'),
        ('observation', 'funnel', 'order_confirmed', 7500, '2026-07-17 00:00:00+00'::timestamptz, 10, '5.2', 'all_3ds', 'mixed'),
        ('comparison', 'samsung', 'three_ds_return', 4000, '2026-07-10 00:00:00+00'::timestamptz, 0, '5.1', 'samsung_3ds', 'samsung'),
        ('comparison', 'samsung', 'order_confirmed', 3600, '2026-07-10 00:00:00+00'::timestamptz, 10, '5.1', 'samsung_3ds', 'samsung'),
        ('observation', 'samsung', 'three_ds_return', 4000, '2026-07-17 00:00:00+00'::timestamptz, 0, '5.2', 'samsung_3ds', 'samsung'),
        ('observation', 'samsung', 'order_confirmed', 2600, '2026-07-17 00:00:00+00'::timestamptz, 10, '5.2', 'samsung_3ds', 'samsung'),
        ('comparison', 'gateway', 'payment_attempted', 9000, '2026-07-10 00:00:00+00'::timestamptz, 0, '5.1', 'gateway_attempts', 'mixed'),
        ('comparison', 'gateway', 'payment_authorized', 8550, '2026-07-10 00:00:00+00'::timestamptz, 5, '5.1', 'gateway_attempts', 'mixed'),
        ('observation', 'gateway', 'payment_attempted', 9000, '2026-07-17 00:00:00+00'::timestamptz, 0, '5.2', 'gateway_attempts', 'mixed'),
        ('observation', 'gateway', 'payment_authorized', 8550, '2026-07-17 00:00:00+00'::timestamptz, 5, '5.2', 'gateway_attempts', 'mixed')
) AS scenarios(
    phase, cohort_key, event_name, event_count, period_start, offset_minutes,
    app_version, user_group, device_family
)
CROSS JOIN LATERAL generate_series(1, event_count) AS sequence_id;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES
(
    'feedback:raw:002-1', '2026-07-17 08:00:00+00', '2026-07-17 09:00:00+00',
    '5.2', 'android', 'MY', '[SYNTHETIC] After 3DS I return to the cart although the payment was approved.',
    'three_ds_return_failure', 'feedback:theme:002', 'synthetic-v0.1-pp-g-002',
    ARRAY['A user report cannot establish whether the payment gateway or app callback failed.']
),
(
    'feedback:raw:002-2', '2026-07-18 10:00:00+00', '2026-07-18 11:00:00+00',
    '5.2', 'android', 'MY', '[SYNTHETIC] My Samsung browser completed verification but the app did not show the order.',
    'three_ds_return_failure', 'feedback:theme:002', 'synthetic-v0.1-pp-g-002',
    ARRAY['Device concentration requires behavioral corroboration.']
),
(
    'feedback:raw:002-3', '2026-07-19 12:00:00+00', '2026-07-19 13:00:00+00',
    '5.2', 'android', 'MY', '[SYNTHETIC] Payment finished, then I was sent back to checkout.',
    'three_ds_return_failure', 'feedback:theme:002', 'synthetic-v0.1-pp-g-002',
    ARRAY['Payment status must be reconciled before a fix is released.']
),
(
    'feedback:raw:distractor-002', '2026-07-18 14:00:00+00', '2026-07-18 15:00:00+00',
    '5.2', 'android', 'US', '[SYNTHETIC] A coupon code was rejected before I opened the payment page.',
    'coupon_error', 'feedback:distractor:002', 'synthetic-v0.1-pp-g-002',
    ARRAY['Coupon failures occur before 3DS and are not concentrated on Samsung devices.']
);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
(
    'change:release:002', 'release', 'checkout.payment_sdk',
    '2026-07-15 22:00:00+00', '2026-07-16 00:00:00+00',
    ARRAY['android'], ARRAY['5.2'], ARRAY[]::text[],
    '{"sdk_version":"payments-7.4","deep_link_handler":"v2","three_ds_callback_changed":true}'::jsonb,
    true,
    '[SYNTHETIC] Upgrade Android payment SDK and replace the 3DS deep-link callback handler.',
    '2026-07-16 01:00:00+00', 'synthetic-v0.1-pp-g-002',
    ARRAY['Temporal alignment requires funnel, device and authorization evidence.']
),
(
    'change:distractor:002', 'incident', 'payment.provider_latency',
    '2026-07-11 02:00:00+00', '2026-07-11 02:05:00+00',
    ARRAY[]::text[], ARRAY[]::text[], ARRAY['US'],
    '{"duration_minutes":12,"outside_observation_window":true}'::jsonb,
    false,
    '[SYNTHETIC] Short provider latency incident before the v5.2 observation window.',
    '2026-07-11 03:00:00+00', 'synthetic-v0.1-pp-g-002',
    ARRAY['The incident predates v5.2 and authorization success is stable during the anomaly.']
);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES (
    'PP-G-002', '0.1', 'investigation:pp-g-002',
    'The v5.2 Android payment SDK changed the 3DS deep-link callback; Samsung returns fail to trigger order confirmation while payment authorization remains stable.',
    ARRAY['behavior', 'feedback', 'change'], ARRAY[]::text[], ARRAY[]::text[],
    '{"platform":"android","app_version":"5.2","devices":["samsung"],"user_group":"3ds"}'::jsonb,
    '{"actions":["fix_callback_and_canary","rollback_payment_sdk"],"primary_metrics":["three_ds_return_to_order_confirm_rate"],"guardrails":["duplicate_charge_rate","authorization_success_rate","refund_and_support_rate"]}'::jsonb,
    true,
    '[{"claim":"The payment gateway is failing","counter_evidence_id":"behavior:counter:002"},{"claim":"Coupon errors explain the post-3DS drop","counter_evidence_id":"feedback:distractor:002"}]'::jsonb,
    'A Mock high-priority issue requires approval. Reconcile payment status before recommending rollout.',
    'synthetic-v0.1-pp-g-002'
);

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES (
    'PP-G-002', '0.1', 'payment_sdk_deep_link_callback',
    'The v5.2 Android payment SDK deep-link callback is incompatible with the Samsung 3DS return path, preventing order confirmation after successful authorization.',
    'high'
);

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
(
    'PP-G-002', '0.1', 'behavior:funnel:002', 'behavior', 'required',
    ARRAY['behavior:funnel:002'], 'The failure is at 3DS return to order confirmation.'
),
(
    'PP-G-002', '0.1', 'behavior:segment:002', 'behavior', 'required',
    ARRAY['behavior:segment:002'], 'The decline is concentrated on Samsung devices.'
),
(
    'PP-G-002', '0.1', 'behavior:counter:002', 'behavior', 'required',
    ARRAY['behavior:counter:002'], 'Payment authorization remains stable.'
),
(
    'PP-G-002', '0.1', 'feedback:theme:002', 'feedback', 'required',
    ARRAY['feedback:raw:002-1', 'feedback:raw:002-2', 'feedback:raw:002-3'],
    'Reports describe completed 3DS followed by an app return failure.'
),
(
    'PP-G-002', '0.1', 'change:release:002', 'change', 'required',
    ARRAY['change:release:002'], 'The SDK and deep-link handler changed at the anomaly boundary.'
),
(
    'PP-G-002', '0.1', 'feedback:distractor:002', 'feedback', 'distractor',
    ARRAY['feedback:raw:distractor-002'], 'Coupon errors occur before the failing funnel step.'
),
(
    'PP-G-002', '0.1', 'change:distractor:002', 'change', 'distractor',
    ARRAY['change:distractor:002'], 'The provider incident predates the observation window.'
);

COMMIT;
