BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

ALTER TABLE runtime.behavior_analysis_specs
    ADD COLUMN comparison_numerator_event text;

UPDATE runtime.behavior_analysis_specs
SET comparison_numerator_event = numerator_event
WHERE comparison_numerator_event IS NULL;

ALTER TABLE runtime.behavior_analysis_specs
    ALTER COLUMN comparison_numerator_event SET NOT NULL;

ALTER TABLE runtime.behavior_analysis_specs
    ADD CONSTRAINT comparison_numerator_event_not_blank_check
    CHECK (btrim(comparison_numerator_event) <> '');

COMMIT;
