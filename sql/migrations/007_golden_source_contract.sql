BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse migration on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

-- Historical incidents are Change records, not a fourth runtime tool/source.
UPDATE evaluation.golden_cases
SET optional_sources = array_remove(optional_sources, 'historical_incident')
WHERE 'historical_incident' = ANY(optional_sources);

ALTER TABLE evaluation.golden_cases
    ADD CONSTRAINT golden_required_sources_known
        CHECK (required_sources <@ ARRAY['behavior', 'feedback', 'change']::text[]),
    ADD CONSTRAINT golden_optional_sources_known
        CHECK (optional_sources <@ ARRAY['behavior', 'feedback', 'change']::text[]),
    ADD CONSTRAINT golden_forbidden_sources_known
        CHECK (forbidden_sources <@ ARRAY['behavior', 'feedback', 'change']::text[]);

COMMIT;
