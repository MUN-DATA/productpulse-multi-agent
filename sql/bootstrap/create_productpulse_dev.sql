-- Run this file while connected to the administrative `postgres` database.
-- It creates only the dedicated ProductPulse development database and is safe to rerun.
SELECT format(
    'CREATE DATABASE %I WITH OWNER %I ENCODING %L TEMPLATE template0',
    'productpulse_dev',
    current_user,
    'UTF8'
)
WHERE NOT EXISTS (
    SELECT 1
    FROM pg_database
    WHERE datname = 'productpulse_dev'
) \gexec
