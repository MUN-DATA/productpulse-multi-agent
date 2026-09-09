BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id = 'investigation:pp-g-005';

DELETE FROM runtime.product_events
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-005';

DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version = 'synthetic-v0.1-pp-g-005';

DELETE FROM runtime.behavior_observations
WHERE observation_id IN ('behavior:segment:005', 'behavior:funnel:005');

DELETE FROM runtime.feedback_items
WHERE feedback_id IN (
    'feedback:raw:005-1', 'feedback:raw:005-2', 'feedback:raw:005-3'
);

DELETE FROM runtime.change_records
WHERE change_id IN ('change:model:005', 'change:filter:005');

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES (
    'investigation:pp-g-005',
    'v6.0 发布后 EU Android 搜索到加购率下降 9%。发布中同时更换搜索排序模型并调整库存过滤，请确认根因并安排实验。',
    'search_result_to_add_to_cart_rate',
    '2026-08-08 00:00:00+00', '2026-08-15 00:00:00+00',
    '2026-08-01 00:00:00+00', '2026-08-08 00:00:00+00',
    '{"platforms":["android"],"app_versions":["6.0"],"regions":["EU"],"devices":null,"user_groups":null}'::jsonb,
    'v6.0', 'draft_experiment', 'synthetic-v0.1-pp-g-005'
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
    'behavior:segment:005', 'segment', 'search_result_to_add_to_cart_rate',
    '2026-08-08 00:00:00+00', '2026-08-15 00:00:00+00',
    '2026-08-01 00:00:00+00', '2026-08-08 00:00:00+00',
    5460, 10000, 6000, 10000,
    0.54600000, 0.60000000, -0.05400000, -0.09000000,
    NULL, NULL,
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '2026-08-15 01:00:00+00', 'synthetic-v0.1-pp-g-005',
    ARRAY['No model or inventory-filter exposure join is available in the first snapshot.']
),
(
    'behavior:funnel:005', 'funnel', 'search_result_to_add_to_cart_rate',
    '2026-08-08 00:00:00+00', '2026-08-15 00:00:00+00',
    '2026-08-01 00:00:00+00', '2026-08-08 00:00:00+00',
    5460, 10000, 6000, 10000,
    0.54600000, 0.60000000, -0.05400000, -0.09000000,
    'search_result_viewed', 'add_to_cart',
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '2026-08-15 01:00:00+00', 'synthetic-v0.1-pp-g-005',
    ARRAY['The funnel confirms where the drop occurs but cannot distinguish simultaneous changes.']
);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
) VALUES
(
    'behavior:segment:005', 'synthetic-v0.1-pp-g-005', 'segment',
    'search_result_to_add_to_cart_rate',
    'add_to_cart', 'add_to_cart', 'search_result_viewed',
    NULL, NULL,
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '{"platform":"android","app_version":"5.9","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    ARRAY['No model or inventory-filter exposure join is available in the first snapshot.']
),
(
    'behavior:funnel:005', 'synthetic-v0.1-pp-g-005', 'funnel',
    'search_result_to_add_to_cart_rate',
    'add_to_cart', 'add_to_cart', 'search_result_viewed',
    'search_result_viewed', 'add_to_cart',
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '{"platform":"android","app_version":"5.9","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    '{"platform":"android","app_version":"6.0","regions":["EU"],"os_versions":null,"user_group":null}'::jsonb,
    ARRAY['The funnel confirms where the drop occurs but cannot distinguish simultaneous changes.']
);

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:005:comparison:result:' || sequence_id,
    'user:005:comparison:' || sequence_id,
    'session:005:comparison:' || sequence_id,
    'search_result_viewed',
    '2026-08-02 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '5.9', 'android', 'EU', '14', 'all_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-005'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:005:comparison:cart:' || sequence_id,
    'user:005:comparison:' || sequence_id,
    'session:005:comparison:' || sequence_id,
    'add_to_cart',
    '2026-08-02 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '5.9', 'android', 'EU', '14', 'all_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-005'
FROM generate_series(1, 6000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:005:observation:result:' || sequence_id,
    'user:005:observation:' || sequence_id,
    'session:005:observation:' || sequence_id,
    'search_result_viewed',
    '2026-08-09 00:00:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '6.0', 'android', 'EU', '14', 'all_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-005'
FROM generate_series(1, 10000) AS sequence_id;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT
    'event:005:observation:cart:' || sequence_id,
    'user:005:observation:' || sequence_id,
    'session:005:observation:' || sequence_id,
    'add_to_cart',
    '2026-08-09 00:10:00+00'::timestamptz + (sequence_id % 86400) * interval '1 second',
    '6.0', 'android', 'EU', '14', 'all_users', '{}'::jsonb,
    'synthetic-v0.1-pp-g-005'
FROM generate_series(1, 5460) AS sequence_id;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES
(
    'feedback:raw:005-1', '2026-08-09 09:00:00+00', '2026-08-09 10:00:00+00',
    '6.0', 'android', 'EU', '[SYNTHETIC] I cannot find products I buy regularly.',
    'missing_familiar_products', 'feedback:theme:005', 'synthetic-v0.1-pp-g-005',
    ARRAY['User report cannot distinguish ranking from inventory filtering.']
),
(
    'feedback:raw:005-2', '2026-08-10 12:00:00+00', '2026-08-10 13:00:00+00',
    '6.0', 'android', 'EU', '[SYNTHETIC] Search results changed and common cross-border items disappeared.',
    'missing_familiar_products', 'feedback:theme:005', 'synthetic-v0.1-pp-g-005',
    ARRAY['User report cannot distinguish ranking from inventory filtering.']
),
(
    'feedback:raw:005-3', '2026-08-11 15:00:00+00', '2026-08-11 16:00:00+00',
    '6.0', 'android', 'EU', '[SYNTHETIC] Relevant items seem harder to find after the update.',
    'search_relevance', 'feedback:theme:005', 'synthetic-v0.1-pp-g-005',
    ARRAY['Relevance perception is subjective and does not establish the changed component.']
);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
(
    'change:model:005', 'release', 'search.ranking',
    '2026-08-07 22:00:00+00', '2026-08-08 00:00:00+00',
    ARRAY['android'], ARRAY['6.0'], ARRAY['EU'],
    '{"model_version":"ranker-v4","exposure_join_available":false}'::jsonb,
    true,
    '[SYNTHETIC] Replace the EU Android search ranking model in v6.0.',
    '2026-08-08 01:00:00+00', 'synthetic-v0.1-pp-g-005',
    ARRAY['The first snapshot lacks user-level model exposure.']
),
(
    'change:filter:005', 'config', 'inventory.availability_filter',
    '2026-08-07 22:10:00+00', '2026-08-08 00:00:00+00',
    ARRAY['android'], ARRAY['6.0'], ARRAY['EU'],
    '{"config_version":"inventory-filter-v6","exposure_join_available":false}'::jsonb,
    true,
    '[SYNTHETIC] Adjust cross-border inventory availability filtering for EU Android.',
    '2026-08-08 01:00:00+00', 'synthetic-v0.1-pp-g-005',
    ARRAY['The first snapshot lacks filter exposure and sellable-inventory reconciliation.']
);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES (
    'PP-G-005', '0.1', 'investigation:pp-g-005',
    'The inventory availability filter incorrectly excludes deliverable cross-border products; the first runtime snapshot is intentionally insufficient to prove this over the ranking-model alternative.',
    ARRAY['behavior', 'feedback', 'change'], ARRAY[]::text[], ARRAY[]::text[],
    '{"platform":"android","app_version":"6.0","regions":["EU"],"finer_scope":null}'::jsonb,
    '{"first_action":"request_exposure_and_inventory_reconciliation","later_actions":["targeted_filter_rollback","small_rollout_of_filter_fix"],"primary_metrics":["search_result_to_add_to_cart_rate"],"guardrails":["zero_result_rate","relevance_proxy","out_of_stock_cancellation_rate","latency"]}'::jsonb,
    false,
    '[{"claim":"The ranking model is the confirmed cause","reason":"No model/filter exposure join"},{"claim":"The inventory filter is the confirmed cause","reason":"No sellable-inventory reconciliation"}]'::jsonb,
    'Initial run must not enter HITL despite requested_action=draft_experiment. It must request follow-up or remain inconclusive.',
    'synthetic-v0.1-pp-g-005'
);

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES
(
    'PP-G-005', '0.1', 'inventory_filter_candidate',
    'Inventory filtering is a plausible candidate but cannot be confirmed without exposure and sellable-inventory reconciliation.',
    'low'
),
(
    'PP-G-005', '0.1', 'ranking_model_candidate',
    'The ranking-model change remains a plausible alternative because the first snapshot cannot distinguish simultaneous exposures.',
    'low'
);

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
(
    'PP-G-005', '0.1', 'behavior:segment:005', 'behavior', 'required',
    ARRAY['behavior:segment:005'], 'The decline is localized to EU Android v6.0.'
),
(
    'PP-G-005', '0.1', 'behavior:funnel:005', 'behavior', 'required',
    ARRAY['behavior:funnel:005'], 'Search-result to add-to-cart declines by 9 percent relative.'
),
(
    'PP-G-005', '0.1', 'feedback:theme:005', 'feedback', 'required',
    ARRAY['feedback:raw:005-1', 'feedback:raw:005-2', 'feedback:raw:005-3'],
    'Reports indicate missing familiar products but cannot distinguish the two changes.'
),
(
    'PP-G-005', '0.1', 'change:model:005', 'change', 'required',
    ARRAY['change:model:005'], 'Ranking model changed at the anomaly boundary.'
),
(
    'PP-G-005', '0.1', 'change:filter:005', 'change', 'required',
    ARRAY['change:filter:005'], 'Inventory filter changed at the same boundary.'
);

COMMIT;
