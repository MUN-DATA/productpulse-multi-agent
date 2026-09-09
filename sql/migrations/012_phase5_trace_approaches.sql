BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

ALTER TABLE runtime.agent_runs DROP CONSTRAINT agent_runs_approach_check;
ALTER TABLE runtime.agent_runs ADD CONSTRAINT agent_runs_approach_check
    CHECK (approach IN ('direct_llm', 'single_agent', 'multi_agent', 'no_reviewer'));

COMMIT;
