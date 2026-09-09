BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

ALTER TABLE runtime.investigations
    ADD COLUMN IF NOT EXISTS task_kind text NOT NULL DEFAULT 'anomaly_diagnosis';

ALTER TABLE runtime.investigations
    DROP CONSTRAINT IF EXISTS investigations_task_kind_check;
ALTER TABLE runtime.investigations
    ADD CONSTRAINT investigations_task_kind_check CHECK (
        task_kind IN (
            'anomaly_diagnosis',
            'opportunity_discovery',
            'pre_release_risk_review'
        )
    );

ALTER TABLE runtime.investigations
    DROP CONSTRAINT IF EXISTS investigations_requested_action_check;
ALTER TABLE runtime.investigations
    ADD CONSTRAINT investigations_requested_action_check CHECK (
        requested_action IN (
            'diagnose_only',
            'draft_issue',
            'draft_experiment',
            'draft_opportunity',
            'draft_release_checklist'
        )
    );

ALTER TABLE runtime.mock_artifacts
    DROP CONSTRAINT IF EXISTS mock_artifacts_artifact_type_check;
ALTER TABLE runtime.mock_artifacts
    ADD CONSTRAINT mock_artifacts_artifact_type_check CHECK (
        artifact_type IN (
            'mock_issue',
            'mock_experiment',
            'mock_opportunity',
            'mock_release_checklist'
        )
    );

ALTER TABLE runtime.approval_decisions
    DROP CONSTRAINT IF EXISTS approval_decisions_requested_action_check;
ALTER TABLE runtime.approval_decisions
    ADD CONSTRAINT approval_decisions_requested_action_check CHECK (
        requested_action IN (
            'draft_issue',
            'draft_experiment',
            'draft_opportunity',
            'draft_release_checklist'
        )
    );

COMMIT;
