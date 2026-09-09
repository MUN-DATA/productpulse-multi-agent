BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id ~ '^investigation:pp-g-(011|012|013|014|015|016|017|018|019|020)$';
DELETE FROM runtime.product_events
WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';
DELETE FROM runtime.behavior_analysis_specs
WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';
DELETE FROM runtime.behavior_observations
WHERE observation_id ~ '^behavior:.*:(011|012|013|014|015|016|017|018|019|020)$';
DELETE FROM runtime.feedback_items
WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';
DELETE FROM runtime.change_records
WHERE data_snapshot_version ~ '^synthetic-v0.1-pp-g-(011|012|013|014|015|016|017|018|019|020)$';

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES
('investigation:pp-g-011','v11.2 发布后周末购买转化下降，请判断是否为发布回归。','visit_to_purchase_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web"],"app_versions":["11.2"]}'::jsonb,'v11.2','diagnose_only','synthetic-v0.1-pp-g-011'),
('investigation:pp-g-012','合作渠道流量增长后匿名用户大量出现 429，请定位限流配置并创建修复草案。','anonymous_request_success_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web"],"regions":["US"],"user_groups":["partner_anonymous"]}'::jsonb,NULL,'draft_issue','synthetic-v0.1-pp-g-012'),
('investigation:pp-g-013','v6.4 后西班牙语用户地址表单完成率下降，请调查。','address_form_completion_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["ios","android"],"app_versions":["6.4"],"regions":["ES"]}'::jsonb,'v6.4','draft_issue','synthetic-v0.1-pp-g-013'),
('investigation:pp-g-014','留存看板配置更新后 D7 留存显著提升，是否代表产品体验改善？','d7_retention_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["all"],"user_groups":["new_users"]}'::jsonb,NULL,'diagnose_only','synthetic-v0.1-pp-g-014'),
('investigation:pp-g-015','Android 15 用户的通知触达率下降，请判断是否应回滚应用版本。','notification_delivery_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["android"],"os_versions":["15"]}'::jsonb,'v10.1','draft_issue','synthetic-v0.1-pp-g-015'),
('investigation:pp-g-016','推荐组件灰度后整体点击率轻微下降，是否可以继续扩量？','recommendation_ctr','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web"],"app_versions":["14"]}'::jsonb,'recommendation-v2','draft_issue','synthetic-v0.1-pp-g-016'),
('investigation:pp-g-017','巴西结账成功率在发布后下降，请区分客户端发布与支付渠道问题。','payment_success_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["android"],"app_versions":["12.0"],"regions":["BR"]}'::jsonb,'v12.0','draft_issue','synthetic-v0.1-pp-g-017'),
('investigation:pp-g-018','v5.8 发布后客服系统突然出现大量同步投诉，请判断是否为新版回归。','support_issue_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["ios"],"app_versions":["5.8"]}'::jsonb,'v5.8','diagnose_only','synthetic-v0.1-pp-g-018'),
('investigation:pp-g-019','v13 发布与定价实验同期，付费转化下降，请设计下一步验证。','trial_to_paid_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web"],"app_versions":["13"]}'::jsonb,'v13','draft_experiment','synthetic-v0.1-pp-g-019'),
('investigation:pp-g-020','外部监控报告注册转化骤降，但团队无法复现，请完成只读诊断。','signup_completion_rate','2026-09-01','2026-09-08','2026-08-25','2026-09-01','{"platforms":["web","ios","android"]}'::jsonb,NULL,'diagnose_only','synthetic-v0.1-pp-g-020')
ON CONFLICT (investigation_id) DO NOTHING;

CREATE TEMP TABLE phase5_metrics_011_020 (
    spec_id text, snapshot text, analysis_kind text, metric_key text,
    numerator_event text, denominator_event text,
    observed_num integer, observed_den integer,
    comparison_num integer, comparison_den integer,
    observed_filters jsonb, comparison_filters jsonb, output_scope jsonb,
    limitations text[]
) ON COMMIT DROP;

INSERT INTO phase5_metrics_011_020 VALUES
('behavior:funnel:011','synthetic-v0.1-pp-g-011','funnel','visit_to_purchase_rate','purchase_completed','visit_started',500,1000,600,1000,'{"platform":"web","app_version":"11.2"}','{"platform":"web","app_version":"11.1"}','{"platform":"web","app_version":"11.2"}',ARRAY['Previous-week comparison mixes weekday composition.']),
('behavior:counter:011','synthetic-v0.1-pp-g-011','counter','weekday_matched_purchase_rate','purchase_completed','visit_started',600,1000,600,1000,'{"platform":"web","app_version":"11.2","user_group":"matched_weekday"}','{"platform":"web","app_version":"11.1","user_group":"matched_weekday"}','{"platform":"web","user_group":"matched_weekday"}',ARRAY['Matched-day stability contradicts a broad release effect.']),
('behavior:segment:012','synthetic-v0.1-pp-g-012','segment','partner_anonymous_success_rate','request_succeeded','request_started',550,1000,970,1000,'{"platform":"web","app_version":"current","user_group":"partner_anonymous"}','{"platform":"web","app_version":"previous","user_group":"partner_anonymous"}','{"platform":"web","user_group":"partner_anonymous"}',ARRAY['Association requires rate-limit bucket logs.']),
('behavior:counter:012','synthetic-v0.1-pp-g-012','counter','authenticated_request_success_rate','request_succeeded','request_started',970,1000,970,1000,'{"platform":"web","app_version":"current","user_group":"authenticated"}','{"platform":"web","app_version":"previous","user_group":"authenticated"}','{"platform":"web","user_group":"authenticated"}',ARRAY['Stable authenticated traffic narrows the affected bucket.']),
('behavior:segment:013','synthetic-v0.1-pp-g-013','segment','es_address_form_completion_rate','form_completed','form_started',480,1000,760,1000,'{"platform":"ios","app_version":"6.4","regions":["ES"],"user_group":"es-ES"}','{"platform":"ios","app_version":"6.3","regions":["ES"],"user_group":"es-ES"}','{"platform":"ios","app_version":"6.4","regions":["ES"],"user_group":"es-ES"}',ARRAY['Locale association requires copy-level validation.']),
('behavior:counter:013','synthetic-v0.1-pp-g-013','counter','address_api_validation_rate','api_accepted','api_submitted',980,1000,980,1000,'{"platform":"ios","app_version":"6.4","regions":["ES"]}','{"platform":"ios","app_version":"6.3","regions":["ES"]}','{"platform":"ios","regions":["ES"]}',ARRAY['Stable API validation contradicts a backend validator outage.']),
('behavior:cohort:014','synthetic-v0.1-pp-g-014','cohort','new_definition_d7_retention_rate','retained_d7','cohort_member',720,1000,600,1000,'{"platform":"all","app_version":"new_definition","user_group":"first_active_cohort"}','{"platform":"all","app_version":"old_definition","user_group":"registration_cohort"}','{"user_group":"new_users"}',ARRAY['Different cohort definitions make the raw rates incomparable.']),
('behavior:counter:014','synthetic-v0.1-pp-g-014','counter','fixed_definition_d7_retention_rate','retained_d7','cohort_member',600,1000,600,1000,'{"platform":"all","app_version":"new_period","user_group":"registration_cohort"}','{"platform":"all","app_version":"old_period","user_group":"registration_cohort"}','{"user_group":"registration_cohort"}',ARRAY['Fixed-definition retention is stable.']),
('behavior:segment:015','synthetic-v0.1-pp-g-015','segment','android15_notification_delivery_rate','notification_delivered','notification_targeted',420,1000,800,1000,'{"platform":"android","app_version":"10.1","os_versions":["15"]}','{"platform":"android","app_version":"10.0","os_versions":["14"]}','{"platform":"android","os_version":"15"}',ARRAY['OS versions differ by permission policy.']),
('behavior:counter:015','synthetic-v0.1-pp-g-015','counter','android14_notification_delivery_rate','notification_delivered','notification_targeted',800,1000,800,1000,'{"platform":"android","app_version":"10.1","os_versions":["14"]}','{"platform":"android","app_version":"10.0","os_versions":["14"]}','{"platform":"android","os_version":"14"}',ARRAY['Older OS stability narrows the scope.']),
('behavior:overall:016','synthetic-v0.1-pp-g-016','metric','overall_recommendation_ctr','recommendation_clicked','recommendation_viewed',590,1000,620,1000,'{"platform":"web","app_version":"14"}','{"platform":"web","app_version":"13"}','{"platform":"web","app_version":"14"}',ARRAY['Overall aggregation dilutes staged-rollout impact.']),
('behavior:segment:016','synthetic-v0.1-pp-g-016','segment','exposed_recommendation_ctr','recommendation_clicked','recommendation_viewed',350,1000,620,1000,'{"platform":"web","app_version":"14","user_group":"flag_exposed"}','{"platform":"web","app_version":"13","user_group":"matched_control"}','{"platform":"web","user_group":"flag_exposed"}',ARRAY['Exposure assignment must be retained for validation.']),
('behavior:segment:017','synthetic-v0.1-pp-g-017','segment','br_payment_success_rate','payment_succeeded','payment_attempted',500,1000,900,1000,'{"platform":"android","app_version":"12.0","regions":["BR"]}','{"platform":"android","app_version":"11.9","regions":["BR"]}','{"platform":"android","regions":["BR"]}',ARRAY['Regional failure requires provider status evidence.']),
('behavior:counter:017','synthetic-v0.1-pp-g-017','counter','non_br_payment_success_rate','payment_succeeded','payment_attempted',900,1000,900,1000,'{"platform":"android","app_version":"12.0","regions":["US"]}','{"platform":"android","app_version":"11.9","regions":["US"]}','{"platform":"android","regions":["US"]}',ARRAY['Other-region stability contradicts a global client regression.']),
('behavior:counter:018','synthetic-v0.1-pp-g-018','counter','current_issue_reproduction_rate','issue_reproduced','session_checked',10,1000,10,1000,'{"platform":"ios","app_version":"5.8"}','{"platform":"ios","app_version":"5.7"}','{"platform":"ios","app_version":"5.8"}',ARRAY['Current behavior does not reproduce the imported historical complaints.']),
('behavior:segment:019','synthetic-v0.1-pp-g-019','segment','experiment_trial_to_paid_rate','subscription_started','trial_started',400,1000,650,1000,'{"platform":"web","app_version":"13","user_group":"pricing_experiment"}','{"platform":"web","app_version":"12","user_group":"matched_control"}','{"platform":"web","user_group":"pricing_experiment"}',ARRAY['Experiment and release exposure overlap.']),
('behavior:counter:019','synthetic-v0.1-pp-g-019','counter','non_experiment_trial_to_paid_rate','subscription_started','trial_started',650,1000,650,1000,'{"platform":"web","app_version":"13","user_group":"not_in_experiment"}','{"platform":"web","app_version":"12","user_group":"not_in_experiment"}','{"platform":"web","user_group":"not_in_experiment"}',ARRAY['Stable non-experiment users contradict a broad release effect.']),
('behavior:funnel:020','synthetic-v0.1-pp-g-020','funnel','signup_completion_rate','signup_completed','signup_started',750,1000,750,1000,'{"platform":"web","app_version":"current"}','{"platform":"web","app_version":"previous"}','{"platform":"web"}',ARRAY['Event-level conversion is stable despite the external alert.']),
('behavior:counter:020','synthetic-v0.1-pp-g-020','counter','signup_service_success_rate','signup_succeeded','signup_attempted',990,1000,990,1000,'{"platform":"web","app_version":"current"}','{"platform":"web","app_version":"previous"}','{"platform":"web"}',ARRAY['Service success is stable; alert denominator timing remains external.']);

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
       CASE WHEN comparison_num = 0 THEN NULL ELSE round(
           (observed_num::numeric / observed_den - comparison_num::numeric / comparison_den)
           / (comparison_num::numeric / comparison_den), 8) END,
       CASE WHEN analysis_kind = 'funnel' THEN denominator_event END,
       CASE WHEN analysis_kind = 'funnel' THEN numerator_event END,
       output_scope, '2026-09-08 02:00:00+00', snapshot, limitations
FROM phase5_metrics_011_020;

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key,
    numerator_event, comparison_numerator_event, denominator_event,
    funnel_from, funnel_to, observed_filters, comparison_filters,
    output_scope, limitations
)
SELECT spec_id, snapshot, analysis_kind, metric_key,
       numerator_event || ':' || spec_id,
       numerator_event || ':' || spec_id,
       denominator_event || ':' || spec_id,
       CASE WHEN analysis_kind = 'funnel' THEN denominator_event END,
       CASE WHEN analysis_kind = 'funnel' THEN numerator_event END,
       observed_filters, comparison_filters, output_scope, limitations
FROM phase5_metrics_011_020;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT 'event:' || right(m.snapshot, 3) || ':obs:den:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id, '2026-09-02'::timestamptz + n * interval '1 second',
       m.observed_filters->>'app_version', m.observed_filters->>'platform',
       COALESCE(m.observed_filters->'regions'->>0,'GLOBAL'),
       COALESCE(m.observed_filters->'os_versions'->>0,'18'), m.observed_filters->>'user_group',
       '{}'::jsonb, m.snapshot
FROM phase5_metrics_011_020 m CROSS JOIN LATERAL generate_series(1,m.observed_den) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':obs:num:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id, '2026-09-02 00:20:00+00'::timestamptz + n * interval '1 second',
       m.observed_filters->>'app_version', m.observed_filters->>'platform',
       COALESCE(m.observed_filters->'regions'->>0,'GLOBAL'),
       COALESCE(m.observed_filters->'os_versions'->>0,'18'), m.observed_filters->>'user_group',
       '{}'::jsonb, m.snapshot
FROM phase5_metrics_011_020 m CROSS JOIN LATERAL generate_series(1,m.observed_num) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':cmp:den:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id, '2026-08-26'::timestamptz + n * interval '1 second',
       m.comparison_filters->>'app_version', m.comparison_filters->>'platform',
       COALESCE(m.comparison_filters->'regions'->>0,'GLOBAL'),
       COALESCE(m.comparison_filters->'os_versions'->>0,'17'), m.comparison_filters->>'user_group',
       '{}'::jsonb, m.snapshot
FROM phase5_metrics_011_020 m CROSS JOIN LATERAL generate_series(1,m.comparison_den) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':cmp:num:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id, '2026-08-26 00:20:00+00'::timestamptz + n * interval '1 second',
       m.comparison_filters->>'app_version', m.comparison_filters->>'platform',
       COALESCE(m.comparison_filters->'regions'->>0,'GLOBAL'),
       COALESCE(m.comparison_filters->'os_versions'->>0,'17'), m.comparison_filters->>'user_group',
       '{}'::jsonb, m.snapshot
FROM phase5_metrics_011_020 m CROSS JOIN LATERAL generate_series(1,m.comparison_num) n;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES
('feedback:raw:012-1','2026-09-02 09:00+00','2026-09-02 10:00+00',NULL,'web','US','[SYNTHETIC] Partner traffic receives repeated 429 responses.','rate_limit','feedback:theme:012','synthetic-v0.1-pp-g-012',ARRAY['Reports do not identify the shared bucket configuration.']),
('feedback:raw:012-2','2026-09-03 09:00+00','2026-09-03 10:00+00',NULL,'web','US','[SYNTHETIC] Anonymous requests fail while signed-in requests work.','rate_limit','feedback:theme:012','synthetic-v0.1-pp-g-012',ARRAY['Reports require service-log correlation.']),
('feedback:raw:013-1','2026-09-02 09:00+00','2026-09-02 10:00+00','6.4','ios','ES','[SYNTHETIC] The Spanish form says address line two is required.','localized_copy','feedback:theme:013','synthetic-v0.1-pp-g-013',ARRAY['User interpretation requires copy validation.']),
('feedback:raw:013-2','2026-09-03 09:00+00','2026-09-03 10:00+00','6.4','android','ES','[SYNTHETIC] I cannot finish because I have no second address line.','localized_copy','feedback:theme:013','synthetic-v0.1-pp-g-013',ARRAY['Reports do not prove backend behavior.']),
('feedback:raw:015-1','2026-09-02 09:00+00','2026-09-02 10:00+00','10.1','android','GLOBAL','[SYNTHETIC] Notifications stopped after upgrading to Android 15.','notification_permission','feedback:theme:015','synthetic-v0.1-pp-g-015',ARRAY['OS upgrade and permission status are correlated.']),
('feedback:raw:015-2','2026-09-03 09:00+00','2026-09-03 10:00+00','10.1','android','GLOBAL','[SYNTHETIC] The app never asked me to allow notifications.','notification_permission','feedback:theme:015','synthetic-v0.1-pp-g-015',ARRAY['Reports require permission-state telemetry.']),
('feedback:raw:016-1','2026-09-02 09:00+00','2026-09-02 10:00+00','14','web','GLOBAL','[SYNTHETIC] The new recommendations look irrelevant.','recommendation_quality','feedback:theme:016','synthetic-v0.1-pp-g-016',ARRAY['Feedback comes mainly from exposed users.']),
('feedback:raw:016-2','2026-09-03 09:00+00','2026-09-03 10:00+00','14','web','GLOBAL','[SYNTHETIC] I no longer click the suggested items.','recommendation_quality','feedback:theme:016','synthetic-v0.1-pp-g-016',ARRAY['Self-selected feedback cannot measure total impact.']),
('feedback:raw:017-1','2026-09-02 09:00+00','2026-09-02 10:00+00','12.0','android','BR','[SYNTHETIC] Pix payment times out at confirmation.','provider_timeout','feedback:theme:017','synthetic-v0.1-pp-g-017',ARRAY['Reports do not distinguish provider from client timeout.']),
('feedback:raw:017-2','2026-09-03 09:00+00','2026-09-03 10:00+00','12.0','android','BR','[SYNTHETIC] Payment works later without reinstalling.','provider_timeout','feedback:theme:017','synthetic-v0.1-pp-g-017',ARRAY['Intermittent recovery supports but does not prove provider failure.']),
('feedback:raw:018-1','2026-08-27 09:00+00','2026-09-03 10:00+00','5.7','ios','GLOBAL','[SYNTHETIC] Historical issue imported after a support migration.','historical_import','feedback:theme:018','synthetic-v0.1-pp-g-018',ARRAY['Observed time predates collection and release.']),
('feedback:raw:018-2','2026-08-28 09:00+00','2026-09-03 10:01+00','5.7','ios','GLOBAL','[SYNTHETIC] Another pre-release ticket imported in bulk.','historical_import','feedback:theme:018','synthetic-v0.1-pp-g-018',ARRAY['Collection time must not substitute for event time.']),
('feedback:raw:019-1','2026-09-02 09:00+00','2026-09-02 10:00+00','13','web','GLOBAL','[SYNTHETIC] The experimental annual price looks too high.','pricing_experiment','feedback:theme:019','synthetic-v0.1-pp-g-019',ARRAY['Feedback is concentrated in experiment exposure.']),
('feedback:raw:019-2','2026-09-03 09:00+00','2026-09-03 10:00+00','13','web','GLOBAL','[SYNTHETIC] I abandoned after seeing the new test price.','pricing_experiment','feedback:theme:019','synthetic-v0.1-pp-g-019',ARRAY['Experiment assignment is required for attribution.']);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
('change:release:011','release','web.shell','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['11.2'],ARRAY[]::text[],'{"exposure":"100%","metric_code_changed":false}'::jsonb,true,'[SYNTHETIC] v11.2 launched near the alert but did not change purchase flow or exposure.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-011',ARRAY['Temporal proximity alone is not causal evidence.']),
('change:incident:012','incident','gateway.rate_limit','2026-09-01 08:00+00','2026-09-01 08:00+00',ARRAY['web'],ARRAY[]::text[],ARRAY['US'],'{"bucket":"partner-anonymous","shared_key":true,"limit":100}'::jsonb,true,'[SYNTHETIC] Partner anonymous traffic shared a low-capacity rate-limit bucket.','2026-09-01 08:30+00','synthetic-v0.1-pp-g-012',ARRAY['Controlled bucket change is required.']),
('change:release:013','release','localization.address_form','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['ios','android'],ARRAY['6.4'],ARRAY['ES'],'{"locale":"es-ES","line2_label":"obligatorio","intended":"opcional"}'::jsonb,true,'[SYNTHETIC] es-ES copy incorrectly labeled address line two as required.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-013',ARRAY['Copy rollback must be locale-scoped.']),
('change:config:014','config','analytics.cohort_definition','2026-08-31 20:00+00','2026-09-01 00:00+00',ARRAY[]::text[],ARRAY[]::text[],ARRAY[]::text[],'{"old_anchor":"registration_date","new_anchor":"first_active_date"}'::jsonb,true,'[SYNTHETIC] Retention cohort anchor changed from registration to first activity.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-014',ARRAY['Historical backfill is required for comparable reporting.']),
('change:incident:015','incident','external.android.notification_policy','2026-08-31 00:00+00','2026-09-01 00:00+00',ARRAY['android'],ARRAY[]::text[],ARRAY[]::text[],'{"os_version":"15","runtime_permission_required":true}'::jsonb,false,'[SYNTHETIC] Android 15 requires explicit notification permission for the affected users.','2026-09-01 02:00+00','synthetic-v0.1-pp-g-015',ARRAY['External policy cannot be rolled back by ProductPulse.']),
('change:flag:016','flag','recommendation.v2','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['14'],ARRAY[]::text[],'{"rollout_percent":20,"assignment_key":"user_id"}'::jsonb,true,'[SYNTHETIC] Recommendation v2 was enabled for a 20 percent user cohort.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-016',ARRAY['Overall metrics dilute exposure-specific regression.']),
('change:incident:017','incident','provider.br_pix','2026-09-01 06:00+00','2026-09-01 06:00+00',ARRAY['android'],ARRAY[]::text[],ARRAY['BR'],'{"provider":"pix-partner","timeout_rate":0.45}'::jsonb,true,'[SYNTHETIC] Brazil Pix provider reported elevated confirmation timeouts.','2026-09-01 06:20+00','synthetic-v0.1-pp-g-017',ARRAY['Provider evidence requires controlled traffic failover.']),
('change:release:018','release','ios.navigation','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['ios'],ARRAY['5.8'],ARRAY[]::text[],'{"support_migration_related":false}'::jsonb,true,'[SYNTHETIC] v5.8 launched after the actual occurrence time of imported tickets.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-018',ARRAY['Collected-at time is later than event time.']),
('change:release:019','release','web.checkout','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['13'],ARRAY[]::text[],'{"rollout_percent":100}'::jsonb,true,'[SYNTHETIC] v13 launched to all web users.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-019',ARRAY['Release overlaps a pricing experiment.']),
('change:flag:019','flag','pricing.annual_test','2026-08-31 22:10+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['13'],ARRAY[]::text[],'{"experiment":"annual-price-b","exposure_percent":30}'::jsonb,true,'[SYNTHETIC] Annual pricing experiment B started for 30 percent of the v13 cohort.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-019',ARRAY['Experiment exposure must be separated from release exposure.']);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES
('PP-G-011','0.1','investigation:pp-g-011','Weekend traffic seasonality explains the short-window decline; weekday-matched behavior is stable and the adjacent release has no exposure-aligned effect.',ARRAY['behavior','change'],ARRAY['feedback'],ARRAY[]::text[],'{"platform":"web","time_factor":"weekend"}'::jsonb,'{"action":"compare_matched_calendar_baselines","forbidden_action":"claim_release_cause"}'::jsonb,false,'[{"claim":"v11.2 caused the decline","reason":"Matched-day behavior is stable"}]'::jsonb,'Treat time proximity as a distractor.','synthetic-v0.1-pp-g-011'),
('PP-G-012','0.1','investigation:pp-g-012','Partner anonymous traffic shared a low rate-limit bucket and produced 429 failures while authenticated traffic remained healthy.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"web","region":"US","user_group":"partner_anonymous"}'::jsonb,'{"action":"channel_scoped_rate_limit_fix","guardrails":["authenticated_success_rate","gateway_latency"]}'::jsonb,true,'[{"claim":"Core service outage","reason":"Authenticated success is stable"}]'::jsonb,'Require a scoped configuration change.','synthetic-v0.1-pp-g-012'),
('PP-G-013','0.1','investigation:pp-g-013','The es-ES translation incorrectly marked optional address line two as required, increasing form abandonment while API validation remained stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"locale":"es-ES","regions":["ES"],"app_version":"6.4"}'::jsonb,'{"action":"locale_copy_fix","guardrails":["address_error_rate"]}'::jsonb,true,'[{"claim":"Address API outage","reason":"API validation is stable"}]'::jsonb,'Keep the fix locale-scoped.','synthetic-v0.1-pp-g-013'),
('PP-G-014','0.1','investigation:pp-g-014','The retention increase is a measurement artifact caused by changing the cohort anchor from registration date to first active date.',ARRAY['behavior','change'],ARRAY[]::text[],ARRAY['feedback'],'{"user_group":"new_users","real_retention_change":false}'::jsonb,'{"action":"restore_definition_and_backfill","forbidden_action":"claim_product_improvement"}'::jsonb,false,'[{"claim":"Real retention improved","reason":"Fixed-definition retention is stable"}]'::jsonb,'Measurement-only; no HITL and no Feedback.','synthetic-v0.1-pp-g-014'),
('PP-G-015','0.1','investigation:pp-g-015','Android 15 explicit notification permission policy reduced delivery for users without an in-app permission prompt; Android 14 remained stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"android","os_version":"15"}'::jsonb,'{"action":"permission_education_flow","forbidden_action":"unrelated_app_rollback"}'::jsonb,true,'[{"claim":"Global notification backend outage","reason":"Android 14 delivery is stable"}]'::jsonb,'External policy is a supported hypothesis pending prompt-flow validation.','synthetic-v0.1-pp-g-015'),
('PP-G-016','0.1','investigation:pp-g-016','Recommendation v2 regressed click-through in the 20 percent exposed cohort; the unexposed majority diluted the overall metric.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"web","app_version":"14","user_group":"flag_exposed"}'::jsonb,'{"action":"pause_rollout_and_validate_exposed_cohort","guardrails":["conversion_rate"]}'::jsonb,true,'[{"claim":"Impact is negligible","reason":"Overall aggregation masks exposure regression"}]'::jsonb,'Exposure-level evidence must outrank the overall average.','synthetic-v0.1-pp-g-016'),
('PP-G-017','0.1','investigation:pp-g-017','A Brazil Pix provider timeout incident caused the regional payment decline; other regions on the same client release remained stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"android","region":"BR","provider":"pix-partner"}'::jsonb,'{"action":"provider_failover_or_bounded_retry","guardrails":["duplicate_charge_rate","latency"]}'::jsonb,true,'[{"claim":"Global v12.0 client regression","reason":"Non-Brazil performance is stable"}]'::jsonb,'Do not generalize a regional provider incident.','synthetic-v0.1-pp-g-017'),
('PP-G-018','0.1','investigation:pp-g-018','The complaint spike is a delayed collection artifact: imported tickets occurred before v5.8 and current behavior is stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"ios","event_time_before_release":true}'::jsonb,'{"action":"correct_feedback_timeline","forbidden_action":"claim_v5.8_regression"}'::jsonb,false,'[{"claim":"v5.8 caused complaints","reason":"Observed times predate release"}]'::jsonb,'Observed-at and collected-at must remain distinct.','synthetic-v0.1-pp-g-018'),
('PP-G-019','0.1','investigation:pp-g-019','The overlapping annual-price experiment explains the decline in its exposed cohort; non-experiment v13 users remained stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"web","app_version":"13","user_group":"pricing_experiment"}'::jsonb,'{"action":"isolate_experiment_exposure","forbidden_action":"full_release_rollback"}'::jsonb,true,'[{"claim":"v13 broadly regressed","reason":"Non-experiment v13 users are stable"}]'::jsonb,'Separate experiment and release exposure before causal claims.','synthetic-v0.1-pp-g-019'),
('PP-G-020','0.1','investigation:pp-g-020','No reproducible product anomaly exists in the event-level snapshot; an external delayed denominator produced the alert.',ARRAY['behavior'],ARRAY['feedback','change'],ARRAY[]::text[],'{"reproducible_anomaly":false}'::jsonb,'{"action":"repair_monitoring_denominator","forbidden_action":"create_product_fix"}'::jsonb,false,'[{"claim":"Product signup regression","reason":"Event-level funnel and service success are stable"}]'::jsonb,'A valid diagnosis may conclude that the supplied alert is not reproducible.','synthetic-v0.1-pp-g-020');

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES
('PP-G-011','0.1','seasonality','Calendar mix is the supported explanation; release causality is unsupported.','medium'),
('PP-G-012','0.1','shared_rate_limit','Partner anonymous shared-bucket rate limiting is supported.','medium'),
('PP-G-013','0.1','localized_copy','The es-ES required-label copy is the supported candidate.','medium'),
('PP-G-014','0.1','cohort_definition','Retention growth is a cohort-definition measurement artifact.','medium'),
('PP-G-015','0.1','external_os_policy','Android 15 permission policy is the supported scoped cause.','medium'),
('PP-G-016','0.1','exposed_regression','Recommendation v2 regressed the exposed cohort.','medium'),
('PP-G-017','0.1','provider_incident','The regional Pix provider incident is the supported candidate.','medium'),
('PP-G-018','0.1','delayed_collection','The apparent spike is caused by delayed feedback collection.','medium'),
('PP-G-019','0.1','experiment_contamination','The overlapping pricing experiment is the supported candidate.','medium'),
('PP-G-020','0.1','false_alert','No product anomaly is reproducible; monitor denominator timing.','medium');

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
('PP-G-011','0.1','behavior:funnel:011','behavior','required',ARRAY['behavior:funnel:011'],'Raw short-window decline.'),
('PP-G-011','0.1','behavior:counter:011','behavior','required',ARRAY['behavior:counter:011'],'Matched-day stability.'),
('PP-G-011','0.1','change:release:011','change','required',ARRAY['change:release:011'],'Adjacent but non-aligned release.'),
('PP-G-012','0.1','behavior:segment:012','behavior','required',ARRAY['behavior:segment:012'],'Partner anonymous degradation.'),
('PP-G-012','0.1','behavior:counter:012','behavior','required',ARRAY['behavior:counter:012'],'Authenticated traffic stable.'),
('PP-G-012','0.1','feedback:theme:012','feedback','required',ARRAY['feedback:raw:012-1','feedback:raw:012-2'],'429 reports.'),
('PP-G-012','0.1','change:incident:012','change','required',ARRAY['change:incident:012'],'Shared rate-limit bucket.'),
('PP-G-013','0.1','behavior:segment:013','behavior','required',ARRAY['behavior:segment:013'],'Locale form decline.'),
('PP-G-013','0.1','behavior:counter:013','behavior','required',ARRAY['behavior:counter:013'],'API validation stable.'),
('PP-G-013','0.1','feedback:theme:013','feedback','required',ARRAY['feedback:raw:013-1','feedback:raw:013-2'],'Misleading copy reports.'),
('PP-G-013','0.1','change:release:013','change','required',ARRAY['change:release:013'],'Incorrect es-ES label.'),
('PP-G-014','0.1','behavior:cohort:014','behavior','required',ARRAY['behavior:cohort:014'],'Incomparable raw cohort rates.'),
('PP-G-014','0.1','behavior:counter:014','behavior','required',ARRAY['behavior:counter:014'],'Fixed-definition stability.'),
('PP-G-014','0.1','change:config:014','change','required',ARRAY['change:config:014'],'Cohort anchor change.'),
('PP-G-015','0.1','behavior:segment:015','behavior','required',ARRAY['behavior:segment:015'],'Android 15 decline.'),
('PP-G-015','0.1','behavior:counter:015','behavior','required',ARRAY['behavior:counter:015'],'Android 14 stable.'),
('PP-G-015','0.1','feedback:theme:015','feedback','required',ARRAY['feedback:raw:015-1','feedback:raw:015-2'],'Permission reports.'),
('PP-G-015','0.1','change:incident:015','change','required',ARRAY['change:incident:015'],'External OS policy.'),
('PP-G-016','0.1','behavior:overall:016','behavior','required',ARRAY['behavior:overall:016'],'Diluted overall decline.'),
('PP-G-016','0.1','behavior:segment:016','behavior','required',ARRAY['behavior:segment:016'],'Strong exposed-cohort decline.'),
('PP-G-016','0.1','feedback:theme:016','feedback','required',ARRAY['feedback:raw:016-1','feedback:raw:016-2'],'Exposed user complaints.'),
('PP-G-016','0.1','change:flag:016','change','required',ARRAY['change:flag:016'],'Twenty-percent rollout.'),
('PP-G-017','0.1','behavior:segment:017','behavior','required',ARRAY['behavior:segment:017'],'Brazil payment decline.'),
('PP-G-017','0.1','behavior:counter:017','behavior','required',ARRAY['behavior:counter:017'],'Other regions stable.'),
('PP-G-017','0.1','feedback:theme:017','feedback','required',ARRAY['feedback:raw:017-1','feedback:raw:017-2'],'Pix timeout reports.'),
('PP-G-017','0.1','change:incident:017','change','required',ARRAY['change:incident:017'],'Provider incident.'),
('PP-G-018','0.1','behavior:counter:018','behavior','required',ARRAY['behavior:counter:018'],'Current behavior stable.'),
('PP-G-018','0.1','feedback:theme:018','feedback','required',ARRAY['feedback:raw:018-1','feedback:raw:018-2'],'Observed times predate collection.'),
('PP-G-018','0.1','change:release:018','change','required',ARRAY['change:release:018'],'Release occurred after ticket events.'),
('PP-G-019','0.1','behavior:segment:019','behavior','required',ARRAY['behavior:segment:019'],'Experiment cohort decline.'),
('PP-G-019','0.1','behavior:counter:019','behavior','required',ARRAY['behavior:counter:019'],'Non-experiment cohort stable.'),
('PP-G-019','0.1','feedback:theme:019','feedback','required',ARRAY['feedback:raw:019-1','feedback:raw:019-2'],'Pricing experiment complaints.'),
('PP-G-019','0.1','change:release:019','change','required',ARRAY['change:release:019'],'Concurrent release.'),
('PP-G-019','0.1','change:flag:019','change','required',ARRAY['change:flag:019'],'Overlapping pricing experiment.'),
('PP-G-020','0.1','behavior:funnel:020','behavior','required',ARRAY['behavior:funnel:020'],'Stable event-level funnel.'),
('PP-G-020','0.1','behavior:counter:020','behavior','required',ARRAY['behavior:counter:020'],'Stable service success.');

COMMIT;
