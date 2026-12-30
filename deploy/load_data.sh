#!/usr/bin/env bash
# Copy the mart schema from the local database into the demo's Postgres.
#
#   deploy/load_data.sh                 into the containers on this computer
#   deploy/load_data.sh ssh user@host   into the containers on a server
#
# Everything happens in one transaction, so a failed load changes nothing and
# visitors never see half the data. It can be run again at any time.
set -euo pipefail

cd "$(dirname "$0")/.."
DB="${MERCHQL_DB:-merchql}"
TABLES="fact_sales dim_date dim_product dim_customer dim_country"

checks() {
    echo "DO \$\$ BEGIN"
    # The copy must have as many rows as the original.
    for table in $TABLES; do
        count=$(psql -X -d "$DB" -Atc "SELECT COUNT(*) FROM mart.$table")
        echo "ASSERT (SELECT COUNT(*) FROM mart.$table) = $count, '$table has the wrong number of rows';"
    done
    cat <<'SQL'
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'merchql_reader'
            AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
        ), 'merchql_reader has special powers';
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_auth_members WHERE member = 'merchql_reader'::regrole
        ), 'merchql_reader belongs to another role';
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND (
                  has_table_privilege('merchql_reader', c.oid,
                      'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
                  OR (n.nspname <> 'mart'
                      AND has_table_privilege('merchql_reader', c.oid, 'SELECT'))
              )
        ), 'merchql_reader can write, or can read outside mart';
    END $$;
SQL
}

load() {
    echo "SET client_min_messages = warning;"
    echo "DROP SCHEMA IF EXISTS mart CASCADE;"
    pg_dump -d "$DB" --schema=mart --no-owner --no-privileges
    # pg_dump empties the search path, so names below include their schema.
    cat sql/schema/04_reader_role.sql
    # The password is read inside the container, so it never leaves the server.
    echo "\\getenv password READER_PASSWORD"
    echo "ALTER ROLE merchql_reader PASSWORD :'password';"
    echo "ANALYZE;"
    checks
}

echo "loading mart from $DB"
load | "$@" docker exec -i merchql-db \
    psql -X -q -o /dev/null -v ON_ERROR_STOP=1 --single-transaction -U postgres -d merchql
echo "loaded, and checked against the original"
