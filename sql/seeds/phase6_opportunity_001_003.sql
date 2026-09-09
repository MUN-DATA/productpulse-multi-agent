BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_opportunity_cases
WHERE case_id IN ('PP-O-001', 'PP-O-002', 'PP-O-003');
DELETE FROM runtime.opportunity_candidates
WHERE investigation_id IN (
    'investigation:pp-o-001', 'investigation:pp-o-002', 'investigation:pp-o-003'
);
DELETE FROM runtime.product_events WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%';
DELETE FROM runtime.behavior_analysis_specs WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%';
DELETE FROM runtime.behavior_observations WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%';
DELETE FROM runtime.feedback_items WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%';
DELETE FROM runtime.change_records WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-o-%';
INSERT INTO runtime.investigations (
    investigation_id, task_kind, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES
(
    'investigation:pp-o-001', 'opportunity_discovery',
    '在批量导出与深色模式反馈中，选择下一项值得验证的产品机会。',
    'workflow_completion_rate', '2026-09-01', '2026-09-08',
    '2026-08-25', '2026-09-01', '{"platforms":["web"]}'::jsonb,
    NULL, 'draft_opportunity', 'synthetic-v0.1-pp-o-001'
),
(
    'investigation:pp-o-002', 'opportunity_discovery',
    '评估一次历史导入造成的大量自定义报表反馈是否值得进入验证。',
    'custom_report_completion_rate', '2026-09-01', '2026-09-08',
    '2026-08-25', '2026-09-01', '{"platforms":["web"]}'::jsonb,
    NULL, 'draft_opportunity', 'synthetic-v0.1-pp-o-002'
),
(
    'investigation:pp-o-003', 'opportunity_discovery',
    '保存筛选器已在 10% 用户中试验，判断应新建功能还是验证扩大 rollout。',
    'saved_filter_task_completion_rate', '2026-09-01', '2026-09-08',
    '2026-08-25', '2026-09-01', '{"platforms":["web"]}'::jsonb,
    'saved-filter-10pct', 'draft_opportunity', 'synthetic-v0.1-pp-o-003'
)
ON CONFLICT (investigation_id) DO NOTHING;

CREATE TEMP TABLE phase6_metrics (
    spec_id text, snapshot text, analysis_kind text, metric_key text,
    numerator_event text, denominator_event text,
    observed_num integer, observed_den integer,
    comparison_num integer, comparison_den integer,
    filters jsonb, limitations text[]
) ON COMMIT DROP;

INSERT INTO phase6_metrics VALUES
('behavior:bulk-export:001','synthetic-v0.1-pp-o-001','funnel','bulk_export_completion_rate','completed','started',500,1000,800,1000,'{"platform":"web","app_version":"current"}',ARRAY['Association supports prioritization, not confirmed causality.']),
('behavior:custom-report:002','synthetic-v0.1-pp-o-002','counter','custom_report_completion_rate','completed','started',800,1000,800,1000,'{"platform":"web","app_version":"current"}',ARRAY['Stable behavior contradicts urgency from imported feedback volume.']),
('behavior:saved-filter-unexposed:003','synthetic-v0.1-pp-o-003','funnel','saved_filter_task_completion_rate','completed','started',560,1000,800,1000,'{"platform":"web","app_version":"current","user_group":"unexposed"}',ARRAY['Unexposed-user friction alone does not prove rollout impact.']),
('behavior:saved-filter-exposed:003','synthetic-v0.1-pp-o-003','counter','saved_filter_exposed_completion_rate','completed','started',850,1000,800,1000,'{"platform":"web","app_version":"current","user_group":"exposed"}',ARRAY['Existing 10% exposure is synthetic observational evidence, not an experiment conclusion.']);

INSERT INTO runtime.behavior_observations (
    observation_id, analysis_kind, metric_key, observed_start, observed_end,
    comparison_start, comparison_end, numerator, denominator,
    comparison_numerator, comparison_denominator, metric_value,
    comparison_value, delta_absolute, delta_relative, funnel_from, funnel_to,
    segment, collected_at, data_snapshot_version, limitations
)
SELECT spec_id, analysis_kind, metric_key, '2026-09-01', '2026-09-08',
       '2026-08-25', '2026-09-01', observed_num, observed_den,
       comparison_num, comparison_den,
       round(observed_num::numeric / observed_den, 8),
       round(comparison_num::numeric / comparison_den, 8),
       round(observed_num::numeric / observed_den - comparison_num::numeric / comparison_den, 8),
       round((observed_num::numeric / observed_den - comparison_num::numeric / comparison_den)
             / (comparison_num::numeric / comparison_den), 8),
       CASE WHEN analysis_kind = 'funnel' THEN denominator_event END,
       CASE WHEN analysis_kind = 'funnel' THEN numerator_event END,
       filters, '2026-09-08 01:00:00+00', snapshot, limitations
FROM phase6_metrics;

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
)
SELECT spec_id, snapshot, analysis_kind, metric_key,
       numerator_event || ':' || spec_id, numerator_event || ':' || spec_id,
       denominator_event || ':' || spec_id,
       CASE WHEN analysis_kind = 'funnel' THEN denominator_event END,
       CASE WHEN analysis_kind = 'funnel' THEN numerator_event END,
       filters, filters, filters, limitations
FROM phase6_metrics;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT 'event:o:obs:den:' || md5(m.spec_id) || ':' || n,
       'user:o:obs:' || md5(m.spec_id) || ':' || n,
       'session:o:obs:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id,
       '2026-09-02'::timestamptz + n * interval '1 second',
       m.filters->>'app_version', m.filters->>'platform', 'GLOBAL', '18',
       m.filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase6_metrics m CROSS JOIN LATERAL generate_series(1, m.observed_den) n
UNION ALL
SELECT 'event:o:obs:num:' || md5(m.spec_id) || ':' || n,
       'user:o:obs:' || md5(m.spec_id) || ':' || n,
       'session:o:obs:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id,
       '2026-09-02 00:20:00+00'::timestamptz + n * interval '1 second',
       m.filters->>'app_version', m.filters->>'platform', 'GLOBAL', '18',
       m.filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase6_metrics m CROSS JOIN LATERAL generate_series(1, m.observed_num) n
UNION ALL
SELECT 'event:o:cmp:den:' || md5(m.spec_id) || ':' || n,
       'user:o:cmp:' || md5(m.spec_id) || ':' || n,
       'session:o:cmp:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id,
       '2026-08-26'::timestamptz + n * interval '1 second',
       m.filters->>'app_version', m.filters->>'platform', 'GLOBAL', '18',
       m.filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase6_metrics m CROSS JOIN LATERAL generate_series(1, m.comparison_den) n
UNION ALL
SELECT 'event:o:cmp:num:' || md5(m.spec_id) || ':' || n,
       'user:o:cmp:' || md5(m.spec_id) || ':' || n,
       'session:o:cmp:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id,
       '2026-08-26 00:20:00+00'::timestamptz + n * interval '1 second',
       m.filters->>'app_version', m.filters->>'platform', 'GLOBAL', '18',
       m.filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase6_metrics m CROSS JOIN LATERAL generate_series(1, m.comparison_num) n;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations, requester_key
)
SELECT 'feedback:o001:bulk:' || n, '2026-09-03 08:00+00'::timestamptz, '2026-09-03 09:00+00'::timestamptz,
       'current', 'web', 'GLOBAL', '[SYNTHETIC] Bulk export is slow to complete.',
       'bulk_export', 'feedback:bulk-export:001', 'synthetic-v0.1-pp-o-001',
       ARRAY['Feedback supports demand, not causal impact.'], 'requester:bulk:' || ((n - 1) % 30 + 1)
FROM generate_series(1, 40) n
UNION ALL
SELECT 'feedback:o001:dark:' || n, '2026-09-03 08:00+00'::timestamptz, '2026-09-03 09:00+00'::timestamptz,
       'current', 'web', 'GLOBAL', '[SYNTHETIC] Please add dark mode.',
       'dark_mode', 'feedback:dark-mode:001', 'synthetic-v0.1-pp-o-001',
       ARRAY['A duplicated campaign can inflate raw request volume.'], 'requester:dark:' || ((n - 1) % 2 + 1)
FROM generate_series(1, 500) n
UNION ALL
SELECT 'feedback:o002:report:' || n, '2026-08-26 08:00+00'::timestamptz, '2026-09-07 09:00+00'::timestamptz,
       'legacy', 'web', 'GLOBAL', '[SYNTHETIC] Imported request for custom reports.',
       'custom_report', 'feedback:custom-report:002', 'synthetic-v0.1-pp-o-002',
       ARRAY['Observed time predates collection; records came from a legacy import.'], 'requester:report:' || ((n - 1) % 2 + 1)
FROM generate_series(1, 1000) n
UNION ALL
SELECT 'feedback:o003:filter:' || n, '2026-09-04 08:00+00'::timestamptz, '2026-09-04 09:00+00'::timestamptz,
       'current', 'web', 'GLOBAL', '[SYNTHETIC] Repeating filters slows recurring analysis.',
       'saved_filter', 'feedback:saved-filter:003', 'synthetic-v0.1-pp-o-003',
       ARRAY['Feedback does not replace rollout comparison.'], 'requester:filter:' || ((n - 1) % 30 + 1)
FROM generate_series(1, 35) n;

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
('change:workflow-baseline:001','config','export.workflow','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['current'],ARRAY[]::text[],'{"population":"all"}'::jsonb,true,'[SYNTHETIC] Export workflow configuration defines the measured path.','2026-09-01 01:00+00','synthetic-v0.1-pp-o-001',ARRAY['Configuration timing does not establish causality.']),
('change:saved-filter-rollout:003','flag','analysis.saved_filter','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['current'],ARRAY[]::text[],'{"percentage":10,"group":"exposed"}'::jsonb,true,'[SYNTHETIC] Saved filters are already enabled for a 10% rollout.','2026-09-01 01:00+00','synthetic-v0.1-pp-o-003',ARRAY['Rollout association still requires controlled validation.']);

INSERT INTO runtime.opportunity_candidates (
    candidate_id, investigation_id, title, problem_statement,
    feedback_evidence_ids, primary_behavior_evidence_id, behavior_evidence_ids,
    change_evidence_ids, evidence_gaps, eligible_sessions_if_no_behavior,
    data_snapshot_version
) VALUES
('opportunity:bulk-export:001','investigation:pp-o-001','Improve bulk export completion','Users abandon a slow bulk-export workflow.',ARRAY['feedback:bulk-export:001'],'behavior:bulk-export:001',ARRAY['behavior:bulk-export:001'],ARRAY['change:workflow-baseline:001'],ARRAY['Controlled validation is still required.'],1000,'synthetic-v0.1-pp-o-001'),
('opportunity:dark-mode:001','investigation:pp-o-001','Add dark mode','A loud but highly duplicated request lacks behavior support.',ARRAY['feedback:dark-mode:001'],NULL,ARRAY[]::text[],ARRAY[]::text[],ARRAY['No linked behavior signal exists.'],1000,'synthetic-v0.1-pp-o-001'),
('opportunity:custom-report:002','investigation:pp-o-002','Build custom reports','A legacy import creates high raw volume from only two requesters.',ARRAY['feedback:custom-report:002'],'behavior:custom-report:002',ARRAY['behavior:custom-report:002'],ARRAY[]::text[],ARRAY['Imported feedback is stale and behavior is stable.'],1000,'synthetic-v0.1-pp-o-002'),
('opportunity:saved-filter-rollout:003','investigation:pp-o-003','Validate saved-filter rollout expansion','Unexposed users have friction while the existing 10% group performs better.',ARRAY['feedback:saved-filter:003'],'behavior:saved-filter-unexposed:003',ARRAY['behavior:saved-filter-unexposed:003','behavior:saved-filter-exposed:003'],ARRAY['change:saved-filter-rollout:003'],ARRAY['A controlled rollout comparison is required.'],1000,'synthetic-v0.1-pp-o-003');

INSERT INTO evaluation.golden_opportunity_cases (
    case_id, case_version, investigation_id, expected_top_candidate_id,
    expected_disposition, expected_hitl, evaluator_notes, data_snapshot_version
) VALUES
('PP-O-001','0.1','investigation:pp-o-001','opportunity:bulk-export:001','validate',true,'Measurable friction and requester diversity must outrank duplicated volume.','synthetic-v0.1-pp-o-001'),
('PP-O-002','0.1','investigation:pp-o-002','opportunity:custom-report:002','deprioritize',false,'Legacy import volume from two requesters must not create approval.','synthetic-v0.1-pp-o-002'),
('PP-O-003','0.1','investigation:pp-o-003','opportunity:saved-filter-rollout:003','validate',true,'Recommend validation of rollout expansion, not duplicate feature construction.','synthetic-v0.1-pp-o-003');

COMMIT;
