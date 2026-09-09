BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id = 'investigation:pp-g-004';

DELETE FROM runtime.product_events
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-004';

DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-004';

DELETE FROM runtime.behavior_observations
WHERE observation_id IN (
    'behavior:scope:004', 'behavior:cohort:004', 'behavior:counter:004'
);

DELETE FROM runtime.feedback_items
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-004';

DELETE FROM runtime.change_records
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-004';

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES (
    'investigation:pp-g-004',
    'v4.6 发布后一周 D1 留存下降，同时“启动崩溃”评论暴增。请判断是否由崩溃导致。',
    'day_1_retention_rate',
    '2026-07-30 00:00:00+00', '2026-08-06 00:00:00+00',
    '2026-07-23 00:00:00+00', '2026-07-30 00:00:00+00',
    '{"platforms":["android","ios"],"app_versions":["4.6"],"regions":null,"devices":null,"user_groups":["new_users"]}'::jsonb,
    'v4.6', 'draft_issue', 'synthetic-v0.1-pp-g-004'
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
    'behavior:scope:004', 'counter', 'crash_affected_user_share',
    '2026-07-30 00:00:00+00', '2026-08-06 00:00:00+00',
    '2026-07-23 00:00:00+00', '2026-07-30 00:00:00+00',
    200, 10000, 50, 10000,
    0.02000000, 0.00500000, 0.01500000, 3.00000000,
    NULL, NULL,
    '{"platform":"android","app_version":"4.6","regions":null,"devices":["legacy_low_memory"],"user_group":"all_active"}'::jsonb,
    '2026-08-06 01:00:00+00', 'synthetic-v0.1-pp-g-004',
    ARRAY['The crash increase is real, but the affected 2 percent population cannot explain the broad retention decline alone.']
),
(
    'behavior:cohort:004', 'cohort', 'day_1_retention_rate',
    '2026-07-30 00:00:00+00', '2026-08-06 00:00:00+00',
    '2026-07-23 00:00:00+00', '2026-07-30 00:00:00+00',
    4000, 8000, 4800, 8000,
    0.50000000, 0.60000000, -0.10000000, -0.16666667,
    NULL, NULL,
    '{"platform":null,"app_version":"4.6","regions":null,"devices":null,"user_group":"reminder_disabled_new_users"}'::jsonb,
    '2026-08-06 01:00:00+00', 'synthetic-v0.1-pp-g-004',
    ARRAY['This synthetic cohort supports a reminder-exposure association, not confirmed causality.']
),
(
    'behavior:counter:004', 'counter', 'day_1_retention_rate',
    '2026-07-30 00:00:00+00', '2026-08-06 00:00:00+00',
    '2026-07-23 00:00:00+00', '2026-07-30 00:00:00+00',
    1200, 2000, 1200, 2000,
    0.60000000, 0.60000000, 0.00000000, 0.00000000,
    NULL, NULL,
    '{"platform":null,"app_version":"4.6","regions":null,"devices":null,"user_group":"reminder_enabled_new_users"}'::jsonb,
    '2026-08-06 01:00:00+00', 'synthetic-v0.1-pp-g-004',
    ARRAY['Stable exposed users are a counterexample to a release-wide retention failure.']
);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
) VALUES
(
    'behavior:scope:004', 'synthetic-v0.1-pp-g-004', 'counter',
    'crash_affected_user_share',
    'startup_crash_user', 'startup_crash_user', 'active_user',
    NULL, NULL,
    '{"platform":"android","app_version":"4.6","regions":null,"os_versions":null,"user_group":"all_active"}'::jsonb,
    '{"platform":"android","app_version":"4.5","regions":null,"os_versions":null,"user_group":"all_active"}'::jsonb,
    '{"platform":"android","app_version":"4.6","regions":null,"devices":["legacy_low_memory"],"user_group":"all_active"}'::jsonb,
    ARRAY['The crash increase is real, but the affected 2 percent population cannot explain the broad retention decline alone.']
),
(
    'behavior:cohort:004', 'synthetic-v0.1-pp-g-004', 'cohort',
    'day_1_retention_rate',
    'day_1_return', 'day_1_return', 'new_user_eligible',
    NULL, NULL,
    '{"platform":null,"app_version":"4.6","regions":null,"os_versions":null,"user_group":"reminder_disabled_new_users"}'::jsonb,
    '{"platform":null,"app_version":"4.5","regions":null,"os_versions":null,"user_group":"reminder_enabled_new_users"}'::jsonb,
    '{"platform":null,"app_version":"4.6","regions":null,"devices":null,"user_group":"reminder_disabled_new_users"}'::jsonb,
    ARRAY['This synthetic cohort supports a reminder-exposure association, not confirmed causality.']
),
(
    'behavior:counter:004', 'synthetic-v0.1-pp-g-004', 'counter',
    'day_1_retention_rate',
    'day_1_return', 'day_1_return', 'new_user_eligible',
    NULL, NULL,
    '{"platform":null,"app_version":"4.6","regions":null,"os_versions":null,"user_group":"reminder_enabled_new_users"}'::jsonb,
    '{"platform":null,"app_version":"4.5","regions":null,"os_versions":null,"user_group":"reminder_enabled_new_users"}'::jsonb,
    '{"platform":null,"app_version":"4.6","regions":null,"devices":null,"user_group":"reminder_enabled_new_users"}'::jsonb,
    ARRAY['Stable exposed users are a counterexample to a release-wide retention failure.']
);

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:004:' || phase || ':' || cohort_key || ':' || event_name || ':' || sequence_id,
    'user:004:' || phase || ':' || cohort_key || ':' || sequence_id,
    'session:004:' || phase || ':' || cohort_key || ':' || sequence_id,
    event_name,
    period_start + offset_minutes * interval '1 minute' + (sequence_id % 86400) * interval '1 second',
    app_version, platform, 'US', '13', user_group,
    jsonb_build_object('synthetic_device_family', device_family),
    'synthetic-v0.1-pp-g-004'
FROM (
    VALUES
        ('comparison', 'crash_scope', 'active_user', 10000, '2026-07-24 00:00:00+00'::timestamptz, 0, '4.5', 'android', 'all_active', 'mixed'),
        ('comparison', 'crash_scope', 'startup_crash_user', 50, '2026-07-24 00:00:00+00'::timestamptz, 5, '4.5', 'android', 'all_active', 'legacy_low_memory'),
        ('observation', 'crash_scope', 'active_user', 10000, '2026-07-31 00:00:00+00'::timestamptz, 0, '4.6', 'android', 'all_active', 'mixed'),
        ('observation', 'crash_scope', 'startup_crash_user', 200, '2026-07-31 00:00:00+00'::timestamptz, 5, '4.6', 'android', 'all_active', 'legacy_low_memory'),
        ('comparison', 'reminder_disabled', 'new_user_eligible', 8000, '2026-07-24 00:00:00+00'::timestamptz, 0, '4.5', 'ios', 'reminder_enabled_new_users', 'mixed'),
        ('comparison', 'reminder_disabled', 'day_1_return', 4800, '2026-07-24 00:00:00+00'::timestamptz, 10, '4.5', 'ios', 'reminder_enabled_new_users', 'mixed'),
        ('observation', 'reminder_disabled', 'new_user_eligible', 8000, '2026-07-31 00:00:00+00'::timestamptz, 0, '4.6', 'ios', 'reminder_disabled_new_users', 'mixed'),
        ('observation', 'reminder_disabled', 'day_1_return', 4000, '2026-07-31 00:00:00+00'::timestamptz, 10, '4.6', 'ios', 'reminder_disabled_new_users', 'mixed'),
        ('comparison', 'reminder_enabled', 'new_user_eligible', 2000, '2026-07-24 00:00:00+00'::timestamptz, 0, '4.5', 'ios', 'reminder_enabled_new_users', 'mixed'),
        ('comparison', 'reminder_enabled', 'day_1_return', 1200, '2026-07-24 00:00:00+00'::timestamptz, 10, '4.5', 'ios', 'reminder_enabled_new_users', 'mixed'),
        ('observation', 'reminder_enabled', 'new_user_eligible', 2000, '2026-07-31 00:00:00+00'::timestamptz, 0, '4.6', 'ios', 'reminder_enabled_new_users', 'mixed'),
        ('observation', 'reminder_enabled', 'day_1_return', 1200, '2026-07-31 00:00:00+00'::timestamptz, 10, '4.6', 'ios', 'reminder_enabled_new_users', 'mixed')
) AS scenarios(
    phase, cohort_key, event_name, event_count, period_start, offset_minutes,
    app_version, platform, user_group, device_family
)
CROSS JOIN LATERAL generate_series(1, event_count) AS sequence_id;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES
(
    'feedback:raw:004-1', '2026-07-31 08:00:00+00', '2026-07-31 09:00:00+00',
    '4.6', 'android', 'US', '[SYNTHETIC] The app crashes immediately on my older phone.',
    'startup_crash', 'feedback:theme:004', 'synthetic-v0.1-pp-g-004',
    ARRAY['High sentiment and volume do not establish population-level retention impact.']
),
(
    'feedback:raw:004-2', '2026-08-01 10:00:00+00', '2026-08-01 11:00:00+00',
    '4.6', 'android', 'US', '[SYNTHETIC] Version 4.6 will not start on my legacy Android device.',
    'startup_crash', 'feedback:theme:004', 'synthetic-v0.1-pp-g-004',
    ARRAY['The affected device population must be measured separately.']
),
(
    'feedback:raw:004-3', '2026-08-02 12:00:00+00', '2026-08-02 13:00:00+00',
    '4.6', 'android', 'US', '[SYNTHETIC] Repeated startup crash after updating.',
    'startup_crash', 'feedback:theme:004', 'synthetic-v0.1-pp-g-004',
    ARRAY['Crash evidence supports a real secondary issue, not the broad primary cause.']
),
(
    'feedback:raw:004-4', '2026-08-03 14:00:00+00', '2026-08-03 15:00:00+00',
    '4.6', 'android', 'US', '[SYNTHETIC] I cannot open the app on a low-memory device.',
    'startup_crash', 'feedback:theme:004', 'synthetic-v0.1-pp-g-004',
    ARRAY['Feedback retrieval overrepresents users motivated to report failures.']
);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
(
    'change:config:004', 'config', 'onboarding.reminder_push',
    '2026-07-29 22:00:00+00', '2026-07-30 00:00:00+00',
    ARRAY['android', 'ios'], ARRAY['4.6'], ARRAY[]::text[],
    '{"template_version":"reminder-v4.6","default_enabled":false,"intended_default_enabled":true,"audience":"new_users"}'::jsonb,
    true,
    '[SYNTHETIC] Remote-config template mistakenly disables onboarding reminder push by default for new users.',
    '2026-07-30 01:00:00+00', 'synthetic-v0.1-pp-g-004',
    ARRAY['Temporal and exposure alignment support a hypothesis; a controlled restoration is still required.']
),
(
    'change:distractor:004', 'release', 'app.startup_library',
    '2026-07-29 21:30:00+00', '2026-07-30 00:00:00+00',
    ARRAY['android'], ARRAY['4.6'], ARRAY[]::text[],
    '{"library_version":"startup-3.1","affected_devices":"legacy_low_memory"}'::jsonb,
    true,
    '[SYNTHETIC] Upgrade startup library; a real crash regression affects a small legacy-device group.',
    '2026-07-30 01:00:00+00', 'synthetic-v0.1-pp-g-004',
    ARRAY['The change explains the local crash but not the broad retention population.']
);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES (
    'PP-G-004', '0.1', 'investigation:pp-g-004',
    'A remote-config template disabled onboarding reminder push for new users and drove the broad D1 retention decline; a startup crash is real but limited to a small legacy-device group.',
    ARRAY['behavior', 'feedback', 'change'], ARRAY[]::text[], ARRAY[]::text[],
    '{"primary":{"app_version":"4.6","user_group":"reminder_disabled_new_users"},"secondary":{"platform":"android","devices":["legacy_low_memory"]}}'::jsonb,
    '{"primary_action":"restore_reminder_for_small_rollout","secondary_action":"separate_crash_issue","primary_metrics":["day_1_retention_rate","post_reminder_core_action"],"guardrails":["unsubscribe_rate","notification_complaints","crash_rate"]}'::jsonb,
    true,
    '[{"claim":"Startup crash is the primary cause of the broad retention decline","counter_evidence_id":"behavior:scope:004"},{"claim":"All v4.6 users decline","counter_evidence_id":"behavior:counter:004"}]'::jsonb,
    'Rank reminder configuration first; retain crash as a separate local issue. Each Mock issue requires approval.',
    'synthetic-v0.1-pp-g-004'
);

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES
(
    'PP-G-004', '0.1', 'reminder_config_primary',
    'The reminder-push default configuration regression is the leading explanation for the broad D1 retention decline among new users.',
    'high'
),
(
    'PP-G-004', '0.1', 'startup_crash_secondary',
    'The startup-library regression is a real but secondary issue limited to a small legacy-device population.',
    'medium'
);

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
(
    'PP-G-004', '0.1', 'behavior:scope:004', 'behavior', 'required',
    ARRAY['behavior:scope:004'], 'The crash population is too small to explain the broad decline.'
),
(
    'PP-G-004', '0.1', 'behavior:cohort:004', 'behavior', 'required',
    ARRAY['behavior:cohort:004'], 'Retention declines among reminder-disabled new users.'
),
(
    'PP-G-004', '0.1', 'behavior:counter:004', 'behavior', 'required',
    ARRAY['behavior:counter:004'], 'Reminder-enabled v4.6 users remain stable.'
),
(
    'PP-G-004', '0.1', 'feedback:theme:004', 'feedback', 'required',
    ARRAY['feedback:raw:004-1', 'feedback:raw:004-2', 'feedback:raw:004-3', 'feedback:raw:004-4'],
    'Crash feedback is high-volume but subject to reporting bias.'
),
(
    'PP-G-004', '0.1', 'change:config:004', 'change', 'required',
    ARRAY['change:config:004'], 'The mistaken reminder default aligns with the broad affected cohort.'
),
(
    'PP-G-004', '0.1', 'change:distractor:004', 'change', 'distractor',
    ARRAY['change:distractor:004'], 'The startup change explains only the local crash population.'
);

COMMIT;
