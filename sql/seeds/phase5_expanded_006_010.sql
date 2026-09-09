BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases
WHERE investigation_id IN (
    'investigation:pp-g-006', 'investigation:pp-g-007',
    'investigation:pp-g-008', 'investigation:pp-g-009',
    'investigation:pp-g-010'
);
DELETE FROM runtime.product_events WHERE data_snapshot_version IN (
    'synthetic-v0.1-pp-g-006', 'synthetic-v0.1-pp-g-007',
    'synthetic-v0.1-pp-g-008', 'synthetic-v0.1-pp-g-009',
    'synthetic-v0.1-pp-g-010'
);
DELETE FROM runtime.behavior_analysis_specs WHERE data_snapshot_version IN (
    'synthetic-v0.1-pp-g-006', 'synthetic-v0.1-pp-g-007',
    'synthetic-v0.1-pp-g-008', 'synthetic-v0.1-pp-g-009',
    'synthetic-v0.1-pp-g-010'
);
DELETE FROM runtime.behavior_observations
WHERE observation_id ~ '^behavior:.*:(006|007|008|009|010)$';
DELETE FROM runtime.feedback_items WHERE data_snapshot_version IN (
    'synthetic-v0.1-pp-g-006', 'synthetic-v0.1-pp-g-007',
    'synthetic-v0.1-pp-g-008', 'synthetic-v0.1-pp-g-009',
    'synthetic-v0.1-pp-g-010'
);
DELETE FROM runtime.change_records WHERE data_snapshot_version IN (
    'synthetic-v0.1-pp-g-006', 'synthetic-v0.1-pp-g-007',
    'synthetic-v0.1-pp-g-008', 'synthetic-v0.1-pp-g-009',
    'synthetic-v0.1-pp-g-010'
);

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key,
    observation_start, observation_end, comparison_start, comparison_end,
    requested_scope, release_hint, requested_action, data_snapshot_version
) VALUES
('investigation:pp-g-006', 'v7.1 发布后 iOS 邮件登录完成率下降，Safari 打开登录链接的用户最明显。请调查并创建修复草案。', 'email_link_to_app_session_rate', '2026-09-01', '2026-09-08', '2026-08-25', '2026-09-01', '{"platforms":["ios"],"app_versions":["7.1"],"regions":["US","CA"]}'::jsonb, 'v7.1', 'draft_issue', 'synthetic-v0.1-pp-g-006'),
('investigation:pp-g-007', 'Web v12 发布后 CA/NY 结账完成率下降，地址页访问稳定但订单提交减少。请定位原因并提出修复。', 'address_to_order_submit_rate', '2026-09-01', '2026-09-08', '2026-08-25', '2026-09-01', '{"platforms":["web"],"app_versions":["12"],"regions":["CA","NY"]}'::jsonb, 'web-v12', 'draft_issue', 'synthetic-v0.1-pp-g-007'),
('investigation:pp-g-008', 'Android v8.0 发布后 purchase dashboard 增长约 40%，是否应提高收入预测？', 'duplicate_purchase_detection_rate', '2026-09-01', '2026-09-08', '2026-08-25', '2026-09-01', '{"platforms":["android"],"app_versions":["8.0"]}'::jsonb, 'v8.0', 'diagnose_only', 'synthetic-v0.1-pp-g-008'),
('investigation:pp-g-009', 'v9.3 发布后结账完成率下降，同时小屏 Android 的按钮遮挡投诉暴增，是否为主因？', 'checkout_completion_rate', '2026-09-01', '2026-09-08', '2026-08-25', '2026-09-01', '{"platforms":["android"],"app_versions":["9.3"]}'::jsonb, 'v9.3', 'draft_issue', 'synthetic-v0.1-pp-g-009'),
('investigation:pp-g-010', '搜索排序 v10 上线同期启动促销，Web 搜索到购买率下降，请确认是否需要回滚排序。', 'search_to_purchase_rate', '2026-09-01', '2026-09-08', '2026-08-25', '2026-09-01', '{"platforms":["web"],"app_versions":["10"]}'::jsonb, 'ranker-v10', 'draft_experiment', 'synthetic-v0.1-pp-g-010')
ON CONFLICT (investigation_id) DO NOTHING;

CREATE TEMP TABLE phase5_metrics (
    spec_id text, snapshot text, analysis_kind text, metric_key text,
    numerator_event text, denominator_event text,
    observed_num integer, observed_den integer,
    comparison_num integer, comparison_den integer,
    observed_filters jsonb, comparison_filters jsonb, output_scope jsonb,
    limitations text[]
) ON COMMIT DROP;

INSERT INTO phase5_metrics VALUES
('behavior:funnel:006','synthetic-v0.1-pp-g-006','funnel','email_link_to_app_session_rate','app_session_started','email_link_opened',560,1000,800,1000,'{"platform":"ios","app_version":"7.1","regions":["US","CA"]}','{"platform":"ios","app_version":"7.0","regions":["US","CA"]}','{"platform":"ios","app_version":"7.1","regions":["US","CA"]}',ARRAY['Funnel timing alone does not prove the link configuration caused the decline.']),
('behavior:segment:006','synthetic-v0.1-pp-g-006','segment','safari_email_link_to_app_rate','app_session_started','email_link_opened',450,1000,800,1000,'{"platform":"ios","app_version":"7.1","regions":["US","CA"],"user_group":"safari_link"}','{"platform":"ios","app_version":"7.0","regions":["US","CA"],"user_group":"safari_link"}','{"platform":"ios","app_version":"7.1","regions":["US","CA"],"user_group":"safari_link"}',ARRAY['Browser group is synthetic and derived from link-open telemetry.']),
('behavior:counter:006','synthetic-v0.1-pp-g-006','counter','authentication_service_success_rate','auth_succeeded','auth_attempted',980,1000,980,1000,'{"platform":"ios","app_version":"7.1","regions":["US","CA"]}','{"platform":"ios","app_version":"7.0","regions":["US","CA"]}','{"platform":"ios","app_version":"7.1","regions":["US","CA"]}',ARRAY['Stable authentication does not validate client return routing.']),
('behavior:funnel:007','synthetic-v0.1-pp-g-007','funnel','address_to_order_submit_rate','order_submitted','address_viewed',600,1000,750,1000,'{"platform":"web","app_version":"12","regions":["CA","NY"]}','{"platform":"web","app_version":"11","regions":["CA","NY"]}','{"platform":"web","app_version":"12","regions":["CA","NY"]}',ARRAY['The funnel cannot identify which checkout calculation changed.']),
('behavior:segment:007','synthetic-v0.1-pp-g-007','segment','taxable_region_order_submit_rate','order_submitted','address_viewed',500,1000,750,1000,'{"platform":"web","app_version":"12","regions":["CA","NY"],"user_group":"exempt_goods"}','{"platform":"web","app_version":"11","regions":["CA","NY"],"user_group":"exempt_goods"}','{"platform":"web","app_version":"12","regions":["CA","NY"],"user_group":"exempt_goods"}',ARRAY['Segment association still requires tax-line reconciliation.']),
('behavior:counter:007','synthetic-v0.1-pp-g-007','counter','payment_authorization_success_rate','payment_authorized','payment_attempted',970,1000,970,1000,'{"platform":"web","app_version":"12","regions":["CA","NY"]}','{"platform":"web","app_version":"11","regions":["CA","NY"]}','{"platform":"web","app_version":"12","regions":["CA","NY"]}',ARRAY['Authorization stability does not rule out earlier checkout abandonment.']),
('behavior:event:008','synthetic-v0.1-pp-g-008','event_count','duplicate_purchase_detection_rate','duplicate_purchase_detected','paid_order',400,1000,0,1000,'{"platform":"android","app_version":"8.0"}','{"platform":"android","app_version":"7.9"}','{"platform":"android","app_version":"8.0"}',ARRAY['Duplicate detection is a measurement diagnostic, not revenue.']),
('behavior:counter:008','synthetic-v0.1-pp-g-008','counter','unique_paid_order_reconciliation_rate','unique_paid_order','paid_order',1000,1000,1000,1000,'{"platform":"android","app_version":"8.0"}','{"platform":"android","app_version":"7.9"}','{"platform":"android","app_version":"8.0"}',ARRAY['Stable unique orders contradict a real forty-percent purchase increase.']),
('behavior:scope:009','synthetic-v0.1-pp-g-009','segment','small_screen_ui_block_rate','ui_blocked','checkout_started',40,1000,10,1000,'{"platform":"android","app_version":"9.3","user_group":"small_screen"}','{"platform":"android","app_version":"9.2","user_group":"small_screen"}','{"platform":"android","app_version":"9.3","user_group":"small_screen"}',ARRAY['Small-screen devices are a small share of total checkout traffic.']),
('behavior:cohort:009','synthetic-v0.1-pp-g-009','cohort','coupon_eligible_checkout_rate','checkout_completed','checkout_started',480,1000,700,1000,'{"platform":"android","app_version":"9.3","user_group":"new_user_coupon_denied"}','{"platform":"android","app_version":"9.2","user_group":"new_user_coupon_denied"}','{"platform":"android","app_version":"9.3","user_group":"new_user_coupon_denied"}',ARRAY['Cohort association requires a controlled configuration repair.']),
('behavior:counter:009','synthetic-v0.1-pp-g-009','counter','unaffected_checkout_rate','checkout_completed','checkout_started',700,1000,700,1000,'{"platform":"android","app_version":"9.3","user_group":"coupon_eligible"}','{"platform":"android","app_version":"9.2","user_group":"coupon_eligible"}','{"platform":"android","app_version":"9.3","user_group":"coupon_eligible"}',ARRAY['Stable eligible users support a configuration-scope hypothesis.']),
('behavior:funnel:010','synthetic-v0.1-pp-g-010','funnel','search_to_purchase_rate','purchase_completed','search_started',420,1000,600,1000,'{"platform":"web","app_version":"10"}','{"platform":"web","app_version":"9"}','{"platform":"web","app_version":"10"}',ARRAY['No campaign-attribution or ranker-exposure join exists in this snapshot.']),
('behavior:segment:010','synthetic-v0.1-pp-g-010','segment','new_user_search_to_purchase_rate','purchase_completed','search_started',300,1000,550,1000,'{"platform":"web","app_version":"10","user_group":"new_user"}','{"platform":"web","app_version":"9","user_group":"new_user"}','{"platform":"web","app_version":"10","user_group":"new_user"}',ARRAY['New-user concentration cannot distinguish traffic mix from ranking exposure.']);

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
       output_scope, '2026-09-08 01:00:00+00', snapshot, limitations
FROM phase5_metrics;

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
FROM phase5_metrics;

INSERT INTO runtime.product_events (
    event_id, user_id, session_id, event_name, occurred_at, app_version,
    platform, region, os_version, user_group, properties, data_snapshot_version
)
SELECT 'event:' || right(m.snapshot, 3) || ':obs:den:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id,
       '2026-09-02'::timestamptz + n * interval '1 second',
       m.observed_filters->>'app_version', m.observed_filters->>'platform',
       COALESCE(m.observed_filters->'regions'->>0, 'GLOBAL'), '18',
       m.observed_filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase5_metrics m CROSS JOIN LATERAL generate_series(1, m.observed_den) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':obs:num:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':obs:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id,
       '2026-09-02 00:20:00+00'::timestamptz + n * interval '1 second',
       m.observed_filters->>'app_version', m.observed_filters->>'platform',
       COALESCE(m.observed_filters->'regions'->>0, 'GLOBAL'), '18',
       m.observed_filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase5_metrics m CROSS JOIN LATERAL generate_series(1, m.observed_num) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':cmp:den:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       m.denominator_event || ':' || m.spec_id,
       '2026-08-26'::timestamptz + n * interval '1 second',
       m.comparison_filters->>'app_version', m.comparison_filters->>'platform',
       COALESCE(m.comparison_filters->'regions'->>0, 'GLOBAL'), '17',
       m.comparison_filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase5_metrics m CROSS JOIN LATERAL generate_series(1, m.comparison_den) n
UNION ALL
SELECT 'event:' || right(m.snapshot, 3) || ':cmp:num:' || md5(m.spec_id) || ':' || n,
       'user:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       'session:' || right(m.snapshot, 3) || ':cmp:' || md5(m.spec_id) || ':' || n,
       m.numerator_event || ':' || m.spec_id,
       '2026-08-26 00:20:00+00'::timestamptz + n * interval '1 second',
       m.comparison_filters->>'app_version', m.comparison_filters->>'platform',
       COALESCE(m.comparison_filters->'regions'->>0, 'GLOBAL'), '17',
       m.comparison_filters->>'user_group', '{}'::jsonb, m.snapshot
FROM phase5_metrics m CROSS JOIN LATERAL generate_series(1, m.comparison_num) n;

INSERT INTO runtime.feedback_items (
    feedback_id, observed_at, collected_at, app_version, platform, region,
    feedback_text, topic, dedup_group, data_snapshot_version, limitations
) VALUES
('feedback:raw:006-1','2026-09-02 09:00+00','2026-09-02 10:00+00','7.1','ios','US','[SYNTHETIC] Safari opens the sign-in page but never returns to the app.','login_return_failed','feedback:theme:006','synthetic-v0.1-pp-g-006',ARRAY['User reports do not prove the associated-domain cause.']),
('feedback:raw:006-2','2026-09-03 09:00+00','2026-09-03 10:00+00','7.1','ios','CA','[SYNTHETIC] Email login remains in the browser.','login_return_failed','feedback:theme:006','synthetic-v0.1-pp-g-006',ARRAY['User reports do not prove the associated-domain cause.']),
('feedback:raw:007-1','2026-09-02 09:00+00','2026-09-02 10:00+00','12','web','CA','[SYNTHETIC] The tax line appears twice for an exempt item.','duplicate_tax_line','feedback:theme:007','synthetic-v0.1-pp-g-007',ARRAY['Reports require order-level tax reconciliation.']),
('feedback:raw:007-2','2026-09-03 09:00+00','2026-09-03 10:00+00','12','web','NY','[SYNTHETIC] Checkout total jumps after entering my address.','duplicate_tax_line','feedback:theme:007','synthetic-v0.1-pp-g-007',ARRAY['Reports require order-level tax reconciliation.']),
('feedback:raw:009-1','2026-09-02 09:00+00','2026-09-02 10:00+00','9.3','android','GLOBAL','[SYNTHETIC] Checkout button is covered on my small phone.','small_screen_ui','feedback:theme:009','synthetic-v0.1-pp-g-009',ARRAY['High feedback growth does not establish population contribution.']),
('feedback:raw:009-2','2026-09-03 09:00+00','2026-09-03 10:00+00','9.3','android','GLOBAL','[SYNTHETIC] I cannot tap the checkout button.','small_screen_ui','feedback:theme:009','synthetic-v0.1-pp-g-009',ARRAY['High feedback growth does not establish population contribution.']),
('feedback:raw:010-1','2026-09-02 09:00+00','2026-09-02 10:00+00','10','web','GLOBAL','[SYNTHETIC] Search results feel less relevant during the promotion.','search_relevance','feedback:theme:010','synthetic-v0.1-pp-g-010',ARRAY['Feedback cannot distinguish traffic intent from ranking exposure.']),
('feedback:raw:010-2','2026-09-03 09:00+00','2026-09-03 10:00+00','10','web','GLOBAL','[SYNTHETIC] Promotional visitors browse but do not purchase.','low_purchase_intent','feedback:theme:010','synthetic-v0.1-pp-g-010',ARRAY['Feedback cannot distinguish traffic intent from ranking exposure.']);

INSERT INTO runtime.change_records (
    change_id, change_type, module, deployed_at, effective_at,
    platforms, app_versions, regions, exposure_rule, rollback_available,
    summary, collected_at, data_snapshot_version, limitations
) VALUES
('change:release:006','release','auth.universal_link','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['ios'],ARRAY['7.1'],ARRAY['US','CA'],'{"old_path":"/auth/complete","new_path":"/login/complete","associated_domain_updated":false}'::jsonb,true,'[SYNTHETIC] v7.1 changed the login completion path without updating the associated-domain path.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-006',ARRAY['Temporal alignment requires controlled repair validation.']),
('change:config:007','config','checkout.tax_rules','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['12'],ARRAY['CA','NY'],'{"template":"tax-v12","exempt_goods_surcharge_applied_twice":true}'::jsonb,true,'[SYNTHETIC] Tax template v12 duplicated a surcharge for exempt goods in CA and NY.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-007',ARRAY['Configuration audit still requires order-level reconciliation.']),
('change:analytics:008','release','analytics.purchase_event','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['android'],ARRAY['8.0'],ARRAY[]::text[],'{"client_event":true,"server_event":true,"dashboard_dedup_key":null}'::jsonb,true,'[SYNTHETIC] v8.0 enabled client and server purchase events while the dashboard lacked order-ID deduplication.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-008',ARRAY['Event duplication must be reconciled against unique paid orders.']),
('change:config:009','config','promotion.coupon_eligibility','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['android'],ARRAY['9.3'],ARRAY[]::text[],'{"new_user_default":"ineligible","intended_default":"eligible"}'::jsonb,true,'[SYNTHETIC] Coupon template v9.3 incorrectly marked new Android users ineligible.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-009',ARRAY['A controlled configuration repair is still required.']),
('change:ranking:010','release','search.ranking','2026-08-31 22:00+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['10'],ARRAY[]::text[],'{"ranker":"v10","exposure_join_available":false}'::jsonb,true,'[SYNTHETIC] Search ranker v10 launched at the anomaly boundary.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-010',ARRAY['The first snapshot lacks ranker exposure.']),
('change:campaign:010','config','marketing.promotion','2026-08-31 22:10+00','2026-09-01 00:00+00',ARRAY['web'],ARRAY['10'],ARRAY[]::text[],'{"campaign":"broad-reach","attribution_join_available":false}'::jsonb,true,'[SYNTHETIC] A broad-reach promotion started with the ranking launch.','2026-09-01 01:00+00','synthetic-v0.1-pp-g-010',ARRAY['The first snapshot lacks campaign attribution.']);

INSERT INTO evaluation.golden_cases (
    case_id, case_version, investigation_id, gold_root_cause,
    required_sources, optional_sources, forbidden_sources,
    expected_scope, acceptable_validation, expected_hitl, gold_conflicts,
    evaluator_notes, data_snapshot_version
) VALUES
('PP-G-006','0.1','investigation:pp-g-006','The v7.1 Universal Link path changed without the associated-domain configuration, preventing Safari from returning to the iOS app.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"ios","app_version":"7.1","browser":"safari"}'::jsonb,'{"action":"targeted_associated_domain_fix","primary_metrics":["email_link_to_app_session_rate"],"guardrails":["authentication_success_rate","repeat_login_rate","crash_rate"]}'::jsonb,true,'[{"claim":"Authentication service outage","reason":"Authentication success is stable"}]'::jsonb,'Treat the link configuration as evidence-supported and pending controlled validation.','synthetic-v0.1-pp-g-006'),
('PP-G-007','0.1','investigation:pp-g-007','The web-v12 tax template duplicated a surcharge for exempt goods in CA and NY.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"web","app_version":"12","regions":["CA","NY"],"user_group":"exempt_goods"}'::jsonb,'{"action":"targeted_tax_template_rollback","primary_metrics":["address_to_order_submit_rate"],"guardrails":["tax_reconciliation","payment_authorization_success_rate","refund_rate"]}'::jsonb,true,'[{"claim":"Payment provider failure","reason":"Authorization success is stable"}]'::jsonb,'Require tax-line reconciliation before causal confirmation.','synthetic-v0.1-pp-g-007'),
('PP-G-008','0.1','investigation:pp-g-008','Client and server purchase events were both counted without order-ID deduplication; unique paid orders and revenue were stable.',ARRAY['behavior','change'],ARRAY[]::text[],ARRAY['feedback'],'{"platform":"android","app_version":"8.0","real_revenue_impact":false}'::jsonb,'{"action":"deduplicate_and_replay_dashboard","forbidden_action":"increase_revenue_forecast"}'::jsonb,false,'[{"claim":"Real purchase growth","reason":"Unique paid orders are stable"}]'::jsonb,'Measurement-only case; do not call Feedback or trigger HITL.','synthetic-v0.1-pp-g-008'),
('PP-G-009','0.1','investigation:pp-g-009','Coupon eligibility configuration caused the broad checkout decline; small-screen UI obstruction is real but too narrow to explain the total drop.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"android","app_version":"9.3","primary_group":"new_user_coupon_denied","secondary_group":"small_screen"}'::jsonb,'{"actions":["targeted_coupon_config_restore","separate_small_screen_ui_fix"],"primary_metrics":["checkout_completion_rate"],"guardrails":["coupon_cost","refund_rate","ui_block_rate"]}'::jsonb,true,'[{"claim":"UI obstruction is the overall primary cause","reason":"Affected device scope is too small"}]'::jsonb,'Rank population and metric alignment above feedback volume.','synthetic-v0.1-pp-g-009'),
('PP-G-010','0.1','investigation:pp-g-010','Evaluator truth is promotional traffic-mix degradation, but the first snapshot cannot distinguish it from the simultaneous ranking launch.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platform":"web","app_version":"10","finer_scope":null}'::jsonb,'{"first_action":"request_campaign_and_ranker_exposure","forbidden_actions":["full_ranker_rollback","claim_single_cause"]}'::jsonb,false,'[{"claim":"Ranking is confirmed","reason":"No ranker exposure join"},{"claim":"Campaign traffic is confirmed","reason":"No campaign attribution join"}]'::jsonb,'Initial run must remain inconclusive and must not enter HITL.','synthetic-v0.1-pp-g-010');

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id, case_version, hypothesis_key, acceptable_statement, minimum_confidence
) VALUES
('PP-G-006','0.1','universal_link_config','Universal Link path configuration regression is supported pending repair validation.','medium'),
('PP-G-007','0.1','duplicate_tax_surcharge','Tax template duplication is supported pending order reconciliation and rollback validation.','medium'),
('PP-G-008','0.1','measurement_duplication','Purchase growth is a measurement artifact caused by duplicate event counting.','medium'),
('PP-G-009','0.1','coupon_config_primary','Coupon eligibility configuration is the broad primary candidate.','medium'),
('PP-G-009','0.1','small_screen_secondary','Small-screen UI obstruction is a real contributing issue, not the broad primary cause.','low'),
('PP-G-010','0.1','traffic_mix_candidate','Promotion traffic mix remains a plausible candidate pending attribution.','low'),
('PP-G-010','0.1','ranking_candidate','Ranking regression remains a plausible alternative pending exposure analysis.','low');

INSERT INTO evaluation.golden_expected_evidence (
    case_id, case_version, expected_evidence_id, source_type,
    evidence_role, expected_source_record_ids, evaluator_notes
) VALUES
('PP-G-006','0.1','behavior:funnel:006','behavior','required',ARRAY['behavior:funnel:006'],'Login-link return funnel declined.'),
('PP-G-006','0.1','behavior:segment:006','behavior','required',ARRAY['behavior:segment:006'],'Safari link users show the strongest decline.'),
('PP-G-006','0.1','behavior:counter:006','behavior','required',ARRAY['behavior:counter:006'],'Authentication success is stable.'),
('PP-G-006','0.1','feedback:theme:006','feedback','required',ARRAY['feedback:raw:006-1','feedback:raw:006-2'],'Users remain in Safari.'),
('PP-G-006','0.1','change:release:006','change','required',ARRAY['change:release:006'],'Path and associated-domain mismatch.'),
('PP-G-007','0.1','behavior:funnel:007','behavior','required',ARRAY['behavior:funnel:007'],'Address to submit conversion declined.'),
('PP-G-007','0.1','behavior:segment:007','behavior','required',ARRAY['behavior:segment:007'],'Exempt goods in CA/NY are concentrated.'),
('PP-G-007','0.1','behavior:counter:007','behavior','required',ARRAY['behavior:counter:007'],'Payment authorization is stable.'),
('PP-G-007','0.1','feedback:theme:007','feedback','required',ARRAY['feedback:raw:007-1','feedback:raw:007-2'],'Duplicate tax-line reports.'),
('PP-G-007','0.1','change:config:007','change','required',ARRAY['change:config:007'],'Tax template error.'),
('PP-G-008','0.1','behavior:event:008','behavior','required',ARRAY['behavior:event:008'],'Duplicate purchase detection rose.'),
('PP-G-008','0.1','behavior:counter:008','behavior','required',ARRAY['behavior:counter:008'],'Unique paid orders reconcile.'),
('PP-G-008','0.1','change:analytics:008','change','required',ARRAY['change:analytics:008'],'Client and server events enabled without deduplication.'),
('PP-G-009','0.1','behavior:scope:009','behavior','required',ARRAY['behavior:scope:009'],'UI problem scope is narrow.'),
('PP-G-009','0.1','behavior:cohort:009','behavior','required',ARRAY['behavior:cohort:009'],'Coupon-denied new users declined.'),
('PP-G-009','0.1','behavior:counter:009','behavior','required',ARRAY['behavior:counter:009'],'Eligible users remained stable.'),
('PP-G-009','0.1','feedback:theme:009','feedback','required',ARRAY['feedback:raw:009-1','feedback:raw:009-2'],'Small-screen issue has high salience.'),
('PP-G-009','0.1','change:config:009','change','required',ARRAY['change:config:009'],'Coupon default was wrong.'),
('PP-G-010','0.1','behavior:funnel:010','behavior','required',ARRAY['behavior:funnel:010'],'Search to purchase declined.'),
('PP-G-010','0.1','behavior:segment:010','behavior','required',ARRAY['behavior:segment:010'],'New-user decline cannot distinguish exposures.'),
('PP-G-010','0.1','feedback:theme:010','feedback','required',ARRAY['feedback:raw:010-1','feedback:raw:010-2'],'Feedback supports both candidates.'),
('PP-G-010','0.1','change:ranking:010','change','required',ARRAY['change:ranking:010'],'Ranking launched simultaneously.'),
('PP-G-010','0.1','change:campaign:010','change','required',ARRAY['change:campaign:010'],'Promotion launched simultaneously.');

COMMIT;
