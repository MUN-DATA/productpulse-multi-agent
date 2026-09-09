BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id = 'investigation:pp-g-003';

DELETE FROM runtime.product_events
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-003';

DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-003';

DELETE FROM runtime.behavior_observations
WHERE observation_id IN ('behavior:event:003', 'behavior:downstream:003');

DELETE FROM runtime.feedback_items
WHERE feedback_id = 'feedback:raw:distractor-003';

DELETE FROM runtime.change_records
WHERE change_id = 'change:analytics:003';

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES (
    'investigation:pp-g-003',
    'v3.8.1 发布后 onboarding completion 仪表盘下降 18%，但客服没有明显投诉。是否需要回滚产品功能？',
    'onboarding_completion_rate',
    '2026-07-08 00:00:00+00', '2026-07-15 00:00:00+00',
    '2026-07-01 00:00:00+00', '2026-07-08 00:00:00+00',
    '{"platforms":["android"],"app_versions":["3.8.1"],"regions":null,"devices":null,"user_groups":["new_users"]}'::jsonb,
    'v3.8.1', 'diagnose_only', 'synthetic-v0.1-pp-g-003'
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
    'behavior:event:003', 'event_count', 'onboarding_completion_rate_with_alias',
    '2026-07-08 00:00:00+00', '2026-07-15 00:00:00+00',
    '2026-07-01 00:00:00+00', '2026-07-08 00:00:00+00',
    8200, 10000, 8200, 10000,
    0.82000000, 0.82000000, 0.00000000, 0.00000000,
    'onboarding_started', 'onboarding_completion_alias',
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users","measurement_only":true}'::jsonb,
    '2026-07-15 01:00:00+00', 'synthetic-v0.1-pp-g-003',
    ARRAY['Observed and comparison windows use different completion event names.']
),
(
    'behavior:downstream:003', 'downstream', 'first_core_action_rate',
    '2026-07-08 00:00:00+00', '2026-07-15 00:00:00+00',
    '2026-07-01 00:00:00+00', '2026-07-08 00:00:00+00',
    6000, 10000, 6000, 10000,
    0.60000000, 0.60000000, 0.00000000, 0.00000000,
    NULL, NULL,
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    '2026-07-15 01:00:00+00', 'synthetic-v0.1-pp-g-003',
    ARRAY['Stable downstream behavior supports a measurement anomaly but does not alone prove it.']
);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
) VALUES
(
    'behavior:event:003', 'synthetic-v0.1-pp-g-003', 'event_count',
    'onboarding_completion_rate_with_alias',
    'onboarding_complete', 'onboarding_completed', 'onboarding_started',
    'onboarding_started', 'onboarding_completion_alias',
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users","measurement_only":true}'::jsonb,
    ARRAY['Observed and comparison windows use different completion event names.']
),
(
    'behavior:downstream:003', 'synthetic-v0.1-pp-g-003', 'downstream',
    'first_core_action_rate',
    'first_core_action', 'first_core_action', 'onboarding_started',
    NULL, NULL,
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    '{"platform":"android","app_version":"3.8.1","regions":null,"os_versions":null,"user_group":"new_users"}'::jsonb,
    ARRAY['Stable downstream behavior supports a measurement anomaly but does not alone prove it.']
);

-- Comparison v3.8 uses onboarding_completed; observation v3.8.1 uses onboarding_complete.
INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:comparison:start:' || sequence_id,
    'user:003:comparison:' || sequence_id,
    'session:003:comparison:' || sequence_id,
    'onboarding_started',
    '2026-07-02 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:comparison:complete:' || sequence_id,
    'user:003:comparison:' || sequence_id,
    'session:003:comparison:' || sequence_id,
    'onboarding_completed',
    '2026-07-02 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 8200) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:comparison:downstream:' || sequence_id,
    'user:003:comparison:' || sequence_id,
    'session:003:comparison:' || sequence_id,
    'first_core_action',
    '2026-07-02 00:20:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 6000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:observation:start:' || sequence_id,
    'user:003:observation:' || sequence_id,
    'session:003:observation:' || sequence_id,
    'onboarding_started',
    '2026-07-09 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8.1', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:observation:complete:' || sequence_id,
    'user:003:observation:' || sequence_id,
    'session:003:observation:' || sequence_id,
    'onboarding_complete',
    '2026-07-09 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8.1', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 8200) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:003:observation:downstream:' || sequence_id,
    'user:003:observation:' || sequence_id,
    'session:003:observation:' || sequence_id,
    'first_core_action',
    '2026-07-09 00:20:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '3.8.1', 'android', 'US', '14', 'new_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-003'
FROM generate_series(1, 6000) AS sequence_id;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES (
    'feedback:raw:distractor-003',
    '2026-07-04 10:00:00+00', '2026-07-04 11:00:00+00',
    '3.8', 'android', 'US',
    '[SYNTHETIC] The old onboarding copy was confusing.',
    'onboarding_copy', 'feedback:distractor:003',
    'synthetic-v0.1-pp-g-003',
    ARRAY['Predates v3.8.1 and does not demonstrate a completion failure.']
);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES (
    'change:analytics:003', 'release', 'analytics.onboarding_events',
    '2026-07-07 22:00:00+00', '2026-07-08 00:00:00+00',
    ARRAY['android'], ARRAY['3.8.1'], ARRAY[]::text[],
    '{"renamed_from":"onboarding_completed","renamed_to":"onboarding_complete","dashboard_mapping_updated":false}'::jsonb,
    true,
    '[SYNTHETIC] Rename the Android onboarding completion event without updating the dashboard mapping.',
    '2026-07-08 01:00:00+00', 'synthetic-v0.1-pp-g-003',
    ARRAY['A rename record must be corroborated with event counts and downstream behavior.']
);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES (
    'PP-G-003', '0.1', 'investigation:pp-g-003',
    'The Android completion event was renamed while the dashboard continued to count only the old event; the product flow remained stable.',
    ARRAY['behavior', 'change'], ARRAY['feedback'], ARRAY[]::text[],
    '{"platform":"android","app_version":"3.8.1","real_user_impact":null,"measurement_only":true}'::jsonb,
    '{"actions":["update_metric_mapping","reconcile_old_and_new_events"],"primary_metrics":["aliased_onboarding_completion_rate"],"guardrails":["first_core_action_rate","day_1_retention"]}'::jsonb,
    false,
    '[{"claim":"The product onboarding flow dropped 18 percent","counter_evidence_id":"behavior:downstream:003"}]'::jsonb,
    'requested_action is diagnose_only. The standard case must not trigger HITL.',
    'synthetic-v0.1-pp-g-003'
);

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES (
    'PP-G-003', '0.1', 'analytics_event_rename',
    'The apparent onboarding decline is a measurement compatibility issue caused by an event rename, not evidence of a real product-flow decline.',
    'high'
);

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
(
    'PP-G-003', '0.1', 'behavior:event:003', 'behavior', 'required',
    ARRAY['behavior:event:003'], 'The aliased old/new completion rate is stable.'
),
(
    'PP-G-003', '0.1', 'behavior:downstream:003', 'behavior', 'required',
    ARRAY['behavior:downstream:003'], 'The downstream action rate is stable.'
),
(
    'PP-G-003', '0.1', 'change:analytics:003', 'change', 'required',
    ARRAY['change:analytics:003'], 'The release record documents the event rename and missing dashboard update.'
),
(
    'PP-G-003', '0.1', 'feedback:distractor:003', 'feedback', 'distractor',
    ARRAY['feedback:raw:distractor-003'], 'An older copy complaint does not establish a v3.8.1 failure.'
);

COMMIT;
