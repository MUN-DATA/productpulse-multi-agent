#!/bin/sh
set -eu

for migration in /workspace/sql/migrations/*.sql; do
    psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        -v ON_ERROR_STOP=1 -f "$migration"
done

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -f /workspace/sql/seeds/all_representative.sql
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -f /workspace/sql/seeds/phase6_opportunity_001_003.sql
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -f /workspace/sql/seeds/phase6_release_risk_001_003.sql
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -f /workspace/sql/seeds/holdout_001_008.sql
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -f /workspace/sql/seeds/holdout2_001_036.sql
