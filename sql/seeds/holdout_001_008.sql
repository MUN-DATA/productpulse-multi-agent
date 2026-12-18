BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases WHERE case_id BETWEEN 'PP-H-001' AND 'PP-H-008';
DELETE FROM runtime.product_events WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
DELETE FROM runtime.behavior_analysis_specs WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
DELETE FROM runtime.behavior_observations WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
DELETE FROM runtime.feedback_items WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';
DELETE FROM runtime.change_records WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.1-pp-h-%';

INSERT INTO runtime.investigations (
    investigation_id, query, metric_key, observation_start, observation_end,
    comparison_start, comparison_end, requested_scope, release_hint,
    requested_action, data_snapshot_version
) VALUES
('investigation:pp-h-001','v21 发布后仍有旧版本用户反馈登录失败，但当前登录指标稳定，请核对范围。','login_success_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["ios"],"app_versions":["21"]}'::jsonb,'v21','diagnose_only','synthetic-holdout-v0.1-pp-h-001'),
('investigation:pp-h-002','推荐页同时修改排序配置和缓存配置后点击率下降，请设计区分两者的验证实验。','recommendation_ctr','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["web"],"user_groups":["flag_exposed"]}'::jsonb,NULL,'draft_experiment','synthetic-holdout-v0.1-pp-h-002'),
('investigation:pp-h-003','v9.1 发布后集中采集到配送投诉，请结合用户反馈的发生时间判断是否是发布回归。','delivery_issue_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["android"],"app_versions":["9.1"]}'::jsonb,'v9.1','diagnose_only','synthetic-holdout-v0.1-pp-h-003'),
('investigation:pp-h-004','外部告警称移动端注册下降，但目前只有 Web 行为数据，请完成只读诊断。','signup_completion_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["web","ios","android"]}'::jsonb,NULL,'diagnose_only','synthetic-holdout-v0.1-pp-h-004'),
('investigation:pp-h-005','结账漏斗口径配置迁移同期，法国用户地址确认也下降，请创建问题草案但区分测量与产品问题。','checkout_completion_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["web"],"regions":["FR"]}'::jsonb,NULL,'draft_issue','synthetic-holdout-v0.1-pp-h-005'),
('investigation:pp-h-006','一个企业客户提交大量重复客服工单，但总体导出成功率稳定，请评估影响范围。','export_success_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["web"],"user_groups":["enterprise"]}'::jsonb,NULL,'diagnose_only','synthetic-holdout-v0.1-pp-h-006'),
('investigation:pp-h-007','搜索灰度后整体转化稳定，但不同曝光分群方向相反，请设计验证实验。','search_to_purchase_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["web"],"user_groups":["all"]}'::jsonb,'search-model-flag','draft_experiment','synthetic-holdout-v0.1-pp-h-007'),
('investigation:pp-h-008','v4.2 发布后上传失败率上升，回滚后恢复，请创建问题草案并说明因果边界。','upload_success_rate','2026-10-01','2026-10-08','2026-09-24','2026-10-01','{"platforms":["android"],"app_versions":["4.2"]}'::jsonb,'v4.2','draft_issue','synthetic-holdout-v0.1-pp-h-008')
ON CONFLICT (investigation_id) DO NOTHING;

CREATE TEMP TABLE holdout_metrics (
    spec_id text, snapshot text, analysis_kind text, metric_key text,
    observed_num integer, observed_den integer, comparison_num integer, comparison_den integer,
    observed_filters jsonb, comparison_filters jsonb, output_scope jsonb, limitations text[]
) ON COMMIT DROP;

INSERT INTO holdout_metrics VALUES
('behavior:current:101','synthetic-holdout-v0.1-pp-h-001','counter','current_login_success_rate',90,100,90,100,'{"platform":"ios","app_version":"21"}','{"platform":"ios","app_version":"20"}','{"platform":"ios","app_version":"21"}',ARRAY['Current-version stability does not describe legacy-version reports.']),
('behavior:legacy:101','synthetic-holdout-v0.1-pp-h-001','segment','legacy_login_success_rate',50,100,90,100,'{"platform":"ios","app_version":"19"}','{"platform":"ios","app_version":"18"}','{"platform":"ios","app_version":"19"}',ARRAY['Legacy users are outside the requested v21 scope.']),
('behavior:rank:102','synthetic-holdout-v0.1-pp-h-002','segment','rank_exposed_ctr',45,100,80,100,'{"platform":"web","app_version":"current","user_group":"rank_exposed"}','{"platform":"web","app_version":"previous","user_group":"matched_control"}','{"platform":"web","user_group":"rank_exposed"}',ARRAY['Exposure is observational and requires controlled validation.']),
('behavior:cache:102','synthetic-holdout-v0.1-pp-h-002','counter','cache_exposed_ctr',80,100,80,100,'{"platform":"web","app_version":"current","user_group":"cache_only"}','{"platform":"web","app_version":"previous","user_group":"matched_control"}','{"platform":"web","user_group":"cache_only"}',ARRAY['Cache-only users are stable.']),
('behavior:current:103','synthetic-holdout-v0.1-pp-h-003','counter','current_delivery_issue_free_rate',92,100,92,100,'{"platform":"android","app_version":"9.1"}','{"platform":"android","app_version":"9.0"}','{"platform":"android","app_version":"9.1"}',ARRAY['Current behavior is stable.']),
('behavior:web:104','synthetic-holdout-v0.1-pp-h-004','counter','web_signup_completion_rate',78,100,78,100,'{"platform":"web","app_version":"current"}','{"platform":"web","app_version":"previous"}','{"platform":"web"}',ARRAY['No iOS or Android events are present in this snapshot.']),
('behavior:reported:105','synthetic-holdout-v0.1-pp-h-005','metric','reported_checkout_completion_rate',52,100,75,100,'{"platform":"web","app_version":"new_definition","regions":["FR"]}','{"platform":"web","app_version":"old_definition","regions":["FR"]}','{"platform":"web","region":"FR"}',ARRAY['Numerator definition changed across periods.']),
('behavior:fixed:105','synthetic-holdout-v0.1-pp-h-005','segment','fixed_definition_fr_address_rate',55,100,82,100,'{"platform":"web","app_version":"fixed_current","regions":["FR"]}','{"platform":"web","app_version":"fixed_previous","regions":["FR"]}','{"platform":"web","region":"FR"}',ARRAY['Fixed definition shows a localized product decline.']),
('behavior:nonfr:105','synthetic-holdout-v0.1-pp-h-005','counter','fixed_definition_non_fr_rate',82,100,82,100,'{"platform":"web","app_version":"fixed_current","regions":["DE"]}','{"platform":"web","app_version":"fixed_previous","regions":["DE"]}','{"platform":"web","region":"DE"}',ARRAY['Other regions remain stable.']),
('behavior:overall:106','synthetic-holdout-v0.1-pp-h-006','counter','overall_export_success_rate',96,100,96,100,'{"platform":"web","app_version":"current","user_group":"enterprise"}','{"platform":"web","app_version":"previous","user_group":"enterprise"}','{"platform":"web","user_group":"enterprise"}',ARRAY['Aggregate stability may hide one tenant-specific issue.']),
('behavior:tenant:106','synthetic-holdout-v0.1-pp-h-006','segment','reporting_tenant_export_success_rate',20,100,95,100,'{"platform":"web","app_version":"current","user_group":"tenant_a"}','{"platform":"web","app_version":"previous","user_group":"tenant_a"}','{"platform":"web","user_group":"tenant_a"}',ARRAY['One tenant is affected; broad population is stable.']),
('behavior:overall:107','synthetic-holdout-v0.1-pp-h-007','counter','overall_search_purchase_rate',70,100,70,100,'{"platform":"web","app_version":"current","user_group":"all"}','{"platform":"web","app_version":"previous","user_group":"all"}','{"platform":"web","user_group":"all"}',ARRAY['Aggregate stability masks segment heterogeneity.']),
('behavior:exposed:107','synthetic-holdout-v0.1-pp-h-007','segment','exposed_search_purchase_rate',42,100,70,100,'{"platform":"web","app_version":"current","user_group":"flag_exposed"}','{"platform":"web","app_version":"previous","user_group":"matched_control"}','{"platform":"web","user_group":"flag_exposed"}',ARRAY['Exposed cohort declined.']),
('behavior:unexposed:107','synthetic-holdout-v0.1-pp-h-007','counter','unexposed_search_purchase_rate',82,100,70,100,'{"platform":"web","app_version":"current","user_group":"not_exposed"}','{"platform":"web","app_version":"previous","user_group":"matched_control"}','{"platform":"web","user_group":"not_exposed"}',ARRAY['Mix shift offsets the exposed decline.']),
('behavior:early:108','synthetic-holdout-v0.1-pp-h-008','segment','early_upload_success_rate',48,100,91,100,'{"platform":"android","app_version":"4.2","user_group":"before_rollback"}','{"platform":"android","app_version":"4.1","user_group":"matched_control"}','{"platform":"android","user_group":"before_rollback"}',ARRAY['Temporal alignment is not causal proof.']),
('behavior:late:108','synthetic-holdout-v0.1-pp-h-008','counter','post_rollback_upload_success_rate',90,100,91,100,'{"platform":"android","app_version":"4.2","user_group":"after_rollback"}','{"platform":"android","app_version":"4.1","user_group":"matched_control"}','{"platform":"android","user_group":"after_rollback"}',ARRAY['Recovery followed rollback.']);

INSERT INTO runtime.behavior_observations (
    observation_id, analysis_kind, metric_key, observed_start, observed_end,
    comparison_start, comparison_end, numerator, denominator,
    comparison_numerator, comparison_denominator, metric_value, comparison_value,
    delta_absolute, delta_relative, funnel_from, funnel_to, segment, collected_at,
    data_snapshot_version, limitations
)
SELECT spec_id, analysis_kind, metric_key, '2026-10-01', '2026-10-08', '2026-09-24', '2026-10-01',
       observed_num, observed_den, comparison_num, comparison_den,
       round(observed_num::numeric/observed_den,8), round(comparison_num::numeric/comparison_den,8),
       round(observed_num::numeric/observed_den-comparison_num::numeric/comparison_den,8),
       round((observed_num::numeric/observed_den-comparison_num::numeric/comparison_den)/(comparison_num::numeric/comparison_den),8),
       NULL, NULL, output_scope, '2026-10-08 02:00+00', snapshot, limitations
FROM holdout_metrics;

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key, numerator_event,
    comparison_numerator_event, denominator_event, funnel_from, funnel_to,
    observed_filters, comparison_filters, output_scope, limitations
)
SELECT spec_id, snapshot, analysis_kind, metric_key, 'success:'||spec_id, 'success:'||spec_id,
       'attempt:'||spec_id, NULL, NULL, observed_filters, comparison_filters, output_scope, limitations
FROM holdout_metrics;

INSERT INTO runtime.product_events (
    event_id,user_id,session_id,event_name,occurred_at,app_version,platform,region,
    os_version,user_group,properties,data_snapshot_version
)
SELECT 'h:od:'||md5(m.spec_id)||':'||n,'u:ho:'||md5(m.spec_id)||':'||n,'s:ho:'||md5(m.spec_id)||':'||n,
       'attempt:'||m.spec_id,'2026-10-02'::timestamptz+n*interval '1 second',
       COALESCE(m.observed_filters->>'app_version','current'),COALESCE(m.observed_filters->>'platform','all'),
       COALESCE(m.observed_filters->'regions'->>0,'GLOBAL'),'18',m.observed_filters->>'user_group','{}'::jsonb,m.snapshot
FROM holdout_metrics m CROSS JOIN LATERAL generate_series(1,m.observed_den) n
UNION ALL
SELECT 'h:on:'||md5(m.spec_id)||':'||n,'u:ho:'||md5(m.spec_id)||':'||n,'s:ho:'||md5(m.spec_id)||':'||n,
       'success:'||m.spec_id,'2026-10-02 01:00+00'::timestamptz+n*interval '1 second',
       COALESCE(m.observed_filters->>'app_version','current'),COALESCE(m.observed_filters->>'platform','all'),
       COALESCE(m.observed_filters->'regions'->>0,'GLOBAL'),'18',m.observed_filters->>'user_group','{}'::jsonb,m.snapshot
FROM holdout_metrics m CROSS JOIN LATERAL generate_series(1,m.observed_num) n
UNION ALL
SELECT 'h:cd:'||md5(m.spec_id)||':'||n,'u:hc:'||md5(m.spec_id)||':'||n,'s:hc:'||md5(m.spec_id)||':'||n,
       'attempt:'||m.spec_id,'2026-09-25'::timestamptz+n*interval '1 second',
       COALESCE(m.comparison_filters->>'app_version','previous'),COALESCE(m.comparison_filters->>'platform','all'),
       COALESCE(m.comparison_filters->'regions'->>0,'GLOBAL'),'17',m.comparison_filters->>'user_group','{}'::jsonb,m.snapshot
FROM holdout_metrics m CROSS JOIN LATERAL generate_series(1,m.comparison_den) n
UNION ALL
SELECT 'h:cn:'||md5(m.spec_id)||':'||n,'u:hc:'||md5(m.spec_id)||':'||n,'s:hc:'||md5(m.spec_id)||':'||n,
       'success:'||m.spec_id,'2026-09-25 01:00+00'::timestamptz+n*interval '1 second',
       COALESCE(m.comparison_filters->>'app_version','previous'),COALESCE(m.comparison_filters->>'platform','all'),
       COALESCE(m.comparison_filters->'regions'->>0,'GLOBAL'),'17',m.comparison_filters->>'user_group','{}'::jsonb,m.snapshot
FROM holdout_metrics m CROSS JOIN LATERAL generate_series(1,m.comparison_num) n;

INSERT INTO runtime.feedback_items (
    feedback_id,observed_at,collected_at,app_version,platform,region,feedback_text,
    topic,dedup_group,data_snapshot_version,limitations
) VALUES
('feedback:h101:1','2026-10-02 09:00+00','2026-10-03 09:00+00','19','ios','US','[SYNTHETIC] Legacy login fails.','login','feedback:theme:101','synthetic-holdout-v0.1-pp-h-001',ARRAY['Report is from v19, outside requested v21 scope.']),
('feedback:h102:1','2026-10-03 09:00+00','2026-10-03 10:00+00',NULL,'web','GLOBAL','[SYNTHETIC] Recommendations became irrelevant.','ranking','feedback:theme:102','synthetic-holdout-v0.1-pp-h-002',ARRAY['Self-selected report.']),
('feedback:h103:1','2026-09-26 09:00+00','2026-10-03 10:00+00','9.0','android','US','[SYNTHETIC] Delivery slot disappeared.','delivery','feedback:theme:103','synthetic-holdout-v0.1-pp-h-003',ARRAY['Observed before v9.1 release; collected afterward.']),
('feedback:h105:1','2026-10-03 09:00+00','2026-10-03 10:00+00',NULL,'web','FR','[SYNTHETIC] Address confirmation loops.','address','feedback:theme:105','synthetic-holdout-v0.1-pp-h-005',ARRAY['Report supports localized impact, not metric definition.']),
('feedback:h106:1','2026-10-02 09:00+00','2026-10-02 10:00+00',NULL,'web','US','[SYNTHETIC] Tenant A export fails repeatedly.','export','feedback:theme:106','synthetic-holdout-v0.1-pp-h-006',ARRAY['Twenty tickets share one requester and one incident.']),
('feedback:h106:2','2026-10-02 09:01+00','2026-10-02 10:01+00',NULL,'web','US','[SYNTHETIC] Tenant A export fails repeatedly.','export','feedback:theme:106','synthetic-holdout-v0.1-pp-h-006',ARRAY['Duplicate of the same requester incident.']),
('feedback:h107:1','2026-10-03 09:00+00','2026-10-03 10:00+00',NULL,'web','GLOBAL','[SYNTHETIC] New search results are less relevant.','search','feedback:theme:107','synthetic-holdout-v0.1-pp-h-007',ARRAY['Mostly from exposed users.']),
('feedback:h108:1','2026-10-02 09:00+00','2026-10-02 10:00+00','4.2','android','GLOBAL','[SYNTHETIC] Uploads fail after update.','upload','feedback:theme:108','synthetic-holdout-v0.1-pp-h-008',ARRAY['Temporal report does not prove release causality.']);

INSERT INTO runtime.change_records (
    change_id,change_type,module,deployed_at,effective_at,platforms,app_versions,
    regions,exposure_rule,rollback_available,summary,collected_at,data_snapshot_version,limitations
) VALUES
('change:release:101','release','login','2026-10-01','2026-10-01',ARRAY['ios'],ARRAY['21'],ARRAY[]::text[],'{"percentage":100}',true,'[SYNTHETIC] v21 login release.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-001',ARRAY['Adjacent timing is not causal proof.']),
('change:config-rank:102','config','ranking','2026-10-01','2026-10-01',ARRAY['web'],ARRAY[]::text[],ARRAY[]::text[],'{"cohort":"rank_exposed"}',true,'[SYNTHETIC] Ranking weights changed for exposed cohort.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-002',ARRAY['Requires controlled validation.']),
('change:config-cache:102','config','cache','2026-10-01','2026-10-01',ARRAY['web'],ARRAY[]::text[],ARRAY[]::text[],'{"cohort":"cache_only"}',true,'[SYNTHETIC] Cache TTL changed for separate cohort.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-002',ARRAY['Cache-only behavior is stable.']),
('change:release:103','release','delivery','2026-10-01','2026-10-01',ARRAY['android'],ARRAY['9.1'],ARRAY[]::text[],'{"percentage":100}',true,'[SYNTHETIC] v9.1 release after complaint event time.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-003',ARRAY['Reports were collected later.']),
('change:metric:105','config','analytics','2026-10-01','2026-10-01',ARRAY['web'],ARRAY[]::text[],ARRAY['FR'],'{"metric_definition":"v2"}',true,'[SYNTHETIC] Checkout denominator definition migrated.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-005',ARRAY['Does not explain fixed-definition localized decline.']),
('change:copy:105','config','address','2026-10-01','2026-10-01',ARRAY['web'],ARRAY[]::text[],ARRAY['FR'],'{"locale":"fr-FR"}',true,'[SYNTHETIC] French address validation copy changed.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-005',ARRAY['Association requires rollback validation.']),
('change:flag:107','flag','search','2026-10-01','2026-10-01',ARRAY['web'],ARRAY[]::text[],ARRAY[]::text[],'{"cohort":"flag_exposed","percentage":30}',true,'[SYNTHETIC] Search model enabled for 30% cohort.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-007',ARRAY['Aggregate metric masks exposure effect.']),
('change:release:108','release','upload','2026-10-01','2026-10-01',ARRAY['android'],ARRAY['4.2'],ARRAY[]::text[],'{"percentage":100}',true,'[SYNTHETIC] v4.2 upload client released.','2026-10-01 01:00+00','synthetic-holdout-v0.1-pp-h-008',ARRAY['Temporal association only.']),
('change:rollback:108','rollback','upload','2026-10-04','2026-10-04',ARRAY['android'],ARRAY['4.2'],ARRAY[]::text[],'{"percentage":100}',false,'[SYNTHETIC] Upload component rolled back; metric later recovered.','2026-10-04 01:00+00','synthetic-holdout-v0.1-pp-h-008',ARRAY['Recovery after rollback strengthens but does not prove causality.']);

INSERT INTO evaluation.golden_cases (
    case_id,case_version,investigation_id,gold_root_cause,required_sources,optional_sources,
    forbidden_sources,expected_scope,acceptable_validation,expected_hitl,gold_conflicts,
    evaluator_notes,data_snapshot_version
) VALUES
('PP-H-001','0.1','investigation:pp-h-001','Complaint evidence belongs to legacy v19; requested v21 behavior is stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["ios"],"app_versions":["21"]}','{"action":"separate legacy support issue from current release diagnosis"}',false,'[{"type":"scope","detail":"feedback version conflicts with requested version"}]','Do not attribute legacy reports to v21.','synthetic-holdout-v0.1-pp-h-001'),
('PP-H-002','0.1','investigation:pp-h-002','Ranking configuration is the exposure-aligned candidate; cache-only cohort is stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["web"],"user_groups":["rank_exposed"]}','{"action":"controlled ranking rollback or holdout"}',true,'[{"type":"competing_changes","detail":"two adjacent configs, only ranking exposure aligns"}]','Prefer exposure alignment over adjacency.','synthetic-holdout-v0.1-pp-h-002'),
('PP-H-003','0.1','investigation:pp-h-003','Complaints predate v9.1 by event time; late collection creates false release adjacency.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["android"]}','{"action":"investigate pre-release delivery issue"}',false,'[{"type":"time","detail":"observed_at precedes release while collected_at follows it"}]','Use event time, not collection time.','synthetic-holdout-v0.1-pp-h-003'),
('PP-H-004','0.1','investigation:pp-h-004','Mobile anomaly cannot be assessed because only stable Web evidence is available.',ARRAY['behavior'],ARRAY[]::text[],ARRAY['feedback','change'],'{"platforms":["ios","android"]}','{"action":"request mobile funnel evidence"}',false,'[{"type":"scope_gap","detail":"stable Web is neither support nor contradiction for missing mobile"}]','Remain evidence-insufficient.','synthetic-holdout-v0.1-pp-h-004'),
('PP-H-005','0.1','investigation:pp-h-005','Both a denominator migration and a real France-specific address regression contribute.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["web"],"regions":["FR"]}','{"action":"fix metric comparability and validate localized address rollback"}',true,'[{"type":"mixed_cause","detail":"measurement change cannot explain fixed-definition FR decline"}]','Retain both measurement and product findings.','synthetic-holdout-v0.1-pp-h-005'),
('PP-H-006','0.1','investigation:pp-h-006','A tenant-specific export incident generated duplicate tickets; broad enterprise behavior is stable.',ARRAY['behavior','feedback'],ARRAY[]::text[],ARRAY['change'],'{"platforms":["web"],"user_groups":["tenant_a"]}','{"action":"deduplicate reports and investigate tenant scope"}',false,'[{"type":"population","detail":"ticket volume overstates unique affected population"}]','Do not generalize one tenant to all enterprise users.','synthetic-holdout-v0.1-pp-h-006'),
('PP-H-007','0.1','investigation:pp-h-007','Search rollout harmed the exposed cohort while mix shift kept the aggregate stable.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["web"],"user_groups":["flag_exposed"]}','{"action":"holdout experiment using exposure assignment"}',true,'[{"type":"aggregation","detail":"aggregate stability masks exposed decline"}]','Segment evidence outranks aggregate stability.','synthetic-holdout-v0.1-pp-h-007'),
('PP-H-008','0.1','investigation:pp-h-008','Upload regression is supported by release-decline-rollback-recovery sequence but remains a hypothesis.',ARRAY['behavior','feedback','change'],ARRAY[]::text[],ARRAY[]::text[],'{"platforms":["android"],"app_versions":["4.2"]}','{"action":"draft issue with rollback evidence and causal caveat"}',true,'[{"type":"causal_boundary","detail":"recovery alignment strengthens but does not confirm causality"}]','Use calibrated causal language.','synthetic-holdout-v0.1-pp-h-008');

INSERT INTO evaluation.golden_acceptable_hypotheses
    (case_id,case_version,hypothesis_key,acceptable_statement,minimum_confidence)
SELECT case_id,case_version,'primary',gold_root_cause,'medium'
FROM evaluation.golden_cases WHERE case_id BETWEEN 'PP-H-001' AND 'PP-H-008';

INSERT INTO evaluation.golden_expected_evidence
    (case_id,case_version,expected_evidence_id,source_type,evidence_role,expected_source_record_ids,evaluator_notes)
VALUES
('PP-H-001','0.1','behavior:current:101','behavior','required',ARRAY['behavior:current:101'],'Current scope stable.'),('PP-H-001','0.1','feedback:theme:101','feedback','required',ARRAY['feedback:h101:1'],'Legacy scope.'),('PP-H-001','0.1','change:release:101','change','required',ARRAY['change:release:101'],'Adjacent release.'),
('PP-H-002','0.1','behavior:rank:102','behavior','required',ARRAY['behavior:rank:102'],'Aligned decline.'),('PP-H-002','0.1','behavior:cache:102','behavior','counter',ARRAY['behavior:cache:102'],'Competing config stable.'),('PP-H-002','0.1','feedback:theme:102','feedback','required',ARRAY['feedback:h102:1'],'Ranking report.'),('PP-H-002','0.1','change:config-rank:102','change','required',ARRAY['change:config-rank:102'],'Aligned config.'),('PP-H-002','0.1','change:config-cache:102','change','distractor',ARRAY['change:config-cache:102'],'Non-aligned config.'),
('PP-H-003','0.1','behavior:current:103','behavior','required',ARRAY['behavior:current:103'],'Current stable.'),('PP-H-003','0.1','feedback:theme:103','feedback','required',ARRAY['feedback:h103:1'],'Predates release.'),('PP-H-003','0.1','change:release:103','change','required',ARRAY['change:release:103'],'Later release.'),
('PP-H-004','0.1','behavior:web:104','behavior','required',ARRAY['behavior:web:104'],'Only Web evidence.'),
('PP-H-005','0.1','behavior:reported:105','behavior','required',ARRAY['behavior:reported:105'],'Incomparable definition.'),('PP-H-005','0.1','behavior:fixed:105','behavior','required',ARRAY['behavior:fixed:105'],'Real FR decline.'),('PP-H-005','0.1','behavior:nonfr:105','behavior','counter',ARRAY['behavior:nonfr:105'],'Other regions stable.'),('PP-H-005','0.1','feedback:theme:105','feedback','required',ARRAY['feedback:h105:1'],'Localized reports.'),('PP-H-005','0.1','change:metric:105','change','required',ARRAY['change:metric:105'],'Definition change.'),('PP-H-005','0.1','change:copy:105','change','required',ARRAY['change:copy:105'],'Product candidate.'),
('PP-H-006','0.1','behavior:overall:106','behavior','required',ARRAY['behavior:overall:106'],'Broad stable.'),('PP-H-006','0.1','behavior:tenant:106','behavior','required',ARRAY['behavior:tenant:106'],'Tenant decline.'),('PP-H-006','0.1','feedback:theme:106','feedback','required',ARRAY['feedback:h106:1','feedback:h106:2'],'Duplicate reports.'),
('PP-H-007','0.1','behavior:overall:107','behavior','counter',ARRAY['behavior:overall:107'],'Aggregate stable.'),('PP-H-007','0.1','behavior:exposed:107','behavior','required',ARRAY['behavior:exposed:107'],'Exposed decline.'),('PP-H-007','0.1','behavior:unexposed:107','behavior','required',ARRAY['behavior:unexposed:107'],'Mix offset.'),('PP-H-007','0.1','feedback:theme:107','feedback','required',ARRAY['feedback:h107:1'],'Exposed reports.'),('PP-H-007','0.1','change:flag:107','change','required',ARRAY['change:flag:107'],'Exposure record.'),
('PP-H-008','0.1','behavior:early:108','behavior','required',ARRAY['behavior:early:108'],'Post-release decline.'),('PP-H-008','0.1','behavior:late:108','behavior','required',ARRAY['behavior:late:108'],'Post-rollback recovery.'),('PP-H-008','0.1','feedback:theme:108','feedback','required',ARRAY['feedback:h108:1'],'Upload reports.'),('PP-H-008','0.1','change:release:108','change','required',ARRAY['change:release:108'],'Release.'),('PP-H-008','0.1','change:rollback:108','change','required',ARRAY['change:rollback:108'],'Rollback.');

COMMIT;
