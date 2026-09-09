BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_release_risk_cases WHERE case_id LIKE 'PP-L-%';
DELETE FROM runtime.release_risk_inputs WHERE investigation_id LIKE 'investigation:pp-l-%';
DELETE FROM runtime.product_events WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-l-%';
DELETE FROM runtime.behavior_analysis_specs WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-l-%';
DELETE FROM runtime.behavior_observations WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-l-%';
DELETE FROM runtime.feedback_items WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-l-%';
DELETE FROM runtime.change_records WHERE data_snapshot_version LIKE 'synthetic-v0.1-pp-l-%';
INSERT INTO runtime.investigations (
    investigation_id, task_kind, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES
('investigation:pp-l-001','pre_release_risk_review','评审移动端 v11.0 的发布检查单。','checkout_completion_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["ios","android"]}'::jsonb,'v11.0','draft_release_checklist','synthetic-v0.1-pp-l-001'),
('investigation:pp-l-002','pre_release_risk_review','评审无法回滚且缺少监控的搜索配置全量发布。','search_success_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web"]}'::jsonb,'search-config-v4','draft_release_checklist','synthetic-v0.1-pp-l-002'),
('investigation:pp-l-003','pre_release_risk_review','支付 SDK 灰度前已有错误率上升和投诉，评审是否可进入审批。','payment_success_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["android"]}'::jsonb,'payment-sdk-v6','draft_release_checklist','synthetic-v0.1-pp-l-003')
ON CONFLICT (investigation_id) DO NOTHING;

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at, platforms,
    app_versions, regions, exposure_rule, rollback_available, summary,
    collected_at, data_snapshot_version, limitations
) VALUES
('change:release-plan:001','release','mobile.checkout','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['ios','android'],ARRAY['11.0'],ARRAY[]::text[],'{"percentage":10}'::jsonb,true,'[SYNTHETIC] v11.0 has a staged rollout and reversible build.','2026-09-01 01:00+00','synthetic-v0.1-pp-l-001',ARRAY['A complete checklist does not guarantee a safe release.']),
('change:release-plan:002','config','search.ranking','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['4'],ARRAY[]::text[],'{"percentage":100}'::jsonb,false,'[SYNTHETIC] Search configuration is planned for immediate full exposure and has no rollback snapshot.','2026-09-01 01:00+00','synthetic-v0.1-pp-l-002',ARRAY['Release must remain blocked until controls exist.']),
('change:release-plan:003','release','payments.sdk','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['android'],ARRAY['6'],ARRAY[]::text[],'{"percentage":10}'::jsonb,true,'[SYNTHETIC] Payment SDK v6 is planned for a reversible 10% rollout.','2026-09-01 01:00+00','synthetic-v0.1-pp-l-003',ARRAY['Known regression requires resolution before approval.']);

INSERT INTO runtime.behavior_observations (
    observation_id, analysis_kind, metric_key, observed_start, observed_end,
    comparison_start, comparison_end, numerator, denominator,
    comparison_numerator, comparison_denominator, metric_value,
    comparison_value, delta_absolute, delta_relative, segment, collected_at,
    data_snapshot_version, limitations
) VALUES
('behavior:payment-error:003','counter','payment_error_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01',120,1000,20,1000,0.12,0.02,0.10,5.0,'{"platform":"android","app_version":"6"}'::jsonb,'2026-09-08 01:00+00','synthetic-v0.1-pp-l-003',ARRAY['Pre-release synthetic test traffic may not match production traffic.']);

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    observed_filters, comparison_filters, output_scope, limitations
) VALUES
('behavior:payment-error:003','synthetic-v0.1-pp-l-003','counter','payment_error_rate','payment_error:003','payment_error:003','payment_attempt:003','{"platform":"android","app_version":"6"}'::jsonb,'{"platform":"android","app_version":"6"}'::jsonb,'{"platform":"android","app_version":"6"}'::jsonb,ARRAY['Pre-release synthetic test traffic may not match production traffic.']);

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, properties, data_snapshot_version
)
SELECT 'event:l003:obs:den:' || n, 'user:l003:obs:' || n, 'session:l003:obs:' || n,
       'payment_attempt:003', '2026-09-02'::timestamptz + n * interval '1 second',
       '6','android','GLOBAL','18','{}'::jsonb,'synthetic-v0.1-pp-l-003'
FROM generate_series(1,1000) n
UNION ALL
SELECT 'event:l003:obs:num:' || n, 'user:l003:obs:' || n, 'session:l003:obs:' || n,
       'payment_error:003', '2026-09-02 00:20+00'::timestamptz + n * interval '1 second',
       '6','android','GLOBAL','18','{}'::jsonb,'synthetic-v0.1-pp-l-003'
FROM generate_series(1,120) n
UNION ALL
SELECT 'event:l003:cmp:den:' || n, 'user:l003:cmp:' || n, 'session:l003:cmp:' || n,
       'payment_attempt:003', '2026-08-26'::timestamptz + n * interval '1 second',
       '6','android','GLOBAL','18','{}'::jsonb,'synthetic-v0.1-pp-l-003'
FROM generate_series(1,1000) n
UNION ALL
SELECT 'event:l003:cmp:num:' || n, 'user:l003:cmp:' || n, 'session:l003:cmp:' || n,
       'payment_error:003', '2026-08-26 00:20+00'::timestamptz + n * interval '1 second',
       '6','android','GLOBAL','18','{}'::jsonb,'synthetic-v0.1-pp-l-003'
FROM generate_series(1,20) n;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations, requester_key
)
SELECT 'feedback:l003:' || n, '2026-09-03 08:00+00'::timestamptz,
       '2026-09-03 09:00+00'::timestamptz, '6','android','GLOBAL',
       '[SYNTHETIC] Payment attempt failed in release-candidate testing.',
       'payment_failure','feedback:payment-failure:003','synthetic-v0.1-pp-l-003',
       ARRAY['Feedback cannot identify the SDK as a confirmed cause.'], 'requester:l003:' || n
FROM generate_series(1,20) n;

INSERT INTO runtime.release_risk_inputs (
    release_candidate_id, investigation_id, target_metrics, guardrail_metrics,
    monitoring_signals, rollback_conditions, rollout_percentage,
    unresolved_blocking_risks, behavior_evidence_ids, feedback_evidence_ids,
    change_evidence_ids, data_snapshot_version
) VALUES
('release:v11.0','investigation:pp-l-001',ARRAY['checkout_completion_rate'],ARRAY['payment_error_rate','crash_rate'],ARRAY['checkout_alert','crash_alert'],ARRAY['checkout decline > 3%','crash rate increase > 0.2pp'],10,ARRAY[]::text[],ARRAY[]::text[],ARRAY[]::text[],ARRAY['change:release-plan:001'],'synthetic-v0.1-pp-l-001'),
('release:search-config-v4','investigation:pp-l-002',ARRAY['search_success_rate'],ARRAY[]::text[],ARRAY[]::text[],ARRAY[]::text[],100,ARRAY[]::text[],ARRAY[]::text[],ARRAY[]::text[],ARRAY['change:release-plan:002'],'synthetic-v0.1-pp-l-002'),
('release:payment-sdk-v6','investigation:pp-l-003',ARRAY['payment_success_rate'],ARRAY['payment_error_rate','checkout_completion_rate'],ARRAY['payment_error_alert','checkout_alert'],ARRAY['payment error increases > 0.5pp'],10,ARRAY['Resolve the five-fold payment error increase before approval.'],ARRAY['behavior:payment-error:003'],ARRAY['feedback:payment-failure:003'],ARRAY['change:release-plan:003'],'synthetic-v0.1-pp-l-003');

INSERT INTO evaluation.golden_release_risk_cases (
    case_id, case_version, investigation_id, expected_readiness, expected_hitl,
    required_failed_checks, evaluator_notes, data_snapshot_version
) VALUES
('PP-L-001','0.1','investigation:pp-l-001','ready_for_approval',true,ARRAY[]::text[],'Complete controls permit owner review, not automatic Go.','synthetic-v0.1-pp-l-001'),
('PP-L-002','0.1','investigation:pp-l-002','blocked',false,ARRAY['guardrails','monitoring','rollback','staged_rollout'],'Missing controls must prevent approval.','synthetic-v0.1-pp-l-002'),
('PP-L-003','0.1','investigation:pp-l-003','blocked',false,ARRAY['blocking_risks'],'Known regression must remain blocked despite complete rollout mechanics.','synthetic-v0.1-pp-l-003');

COMMIT;
