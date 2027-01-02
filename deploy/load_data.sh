#!/usr/bin/env bash
# Copy one dataset from this computer's Postgres into the demo's Postgres.
#
#   deploy/load_data.sh retail_uk                 into the containers on this computer
#   deploy/load_data.sh retail_uk ssh user@host   into the containers on a server
#
# The name is one from datasets.json. Each dataset has its own database, which is
# created if it is missing. The copy happens in one transaction, so a failed load
# changes nothing and visitors never see half the data. It can be run again at
# any time.
set -euo pipefail

cd "$(dirname "$0")/.."

case "${1:-}" in
    retail_uk) ROLE_SQL=sql/schema/04_reader_role.sql ;;
    amazon_us) ROLE_SQL=sql/amazon_us/02_reader_role.sql ;;
    *)
        echo "usage: deploy/load_data.sh retail_uk|amazon_us [ssh user@host]" >&2
        exit 1
        ;;
esac

setting() {
    python3 -c 'import json, sys; print(json.load(open("datasets.json"))[sys.argv[1]][sys.argv[2]])' "$@"
}
DB=$(setting "$1" MERCHQL_DB)
SCHEMA=$(setting "$1" MERCHQL_SCHEMA)
ROLE=$(setting "$1" MERCHQL_ROLE)
shift # what is left is the ssh command, if there is one

TABLES=$(psql -X -d "$DB" -Atc "SELECT tablename FROM pg_tables WHERE schemaname = '$SCHEMA'")
if [ -z "$TABLES" ]; then
    echo "there are no tables in $DB.$SCHEMA, so build it first" >&2
    exit 1
fi

checks() {
    echo "DO \$\$ BEGIN"
    # The copy must have as many rows as the original.
    for table in $TABLES; do
        count=$(psql -X -d "$DB" -Atc "SELECT COUNT(*) FROM $SCHEMA.$table")
        echo "ASSERT (SELECT COUNT(*) FROM $SCHEMA.$table) = $count, '$table has the wrong number of rows';"
    done
    cat <<SQL
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = '$ROLE'
            AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
        ), '$ROLE has special powers';
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_auth_members WHERE member = '$ROLE'::regrole
        ), '$ROLE belongs to another role';
        ASSERT NOT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND (
                  has_table_privilege('$ROLE', c.oid,
                      'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
                  OR (n.nspname <> '$SCHEMA'
                      AND has_table_privilege('$ROLE', c.oid, 'SELECT'))
              )
        ), '$ROLE can write, or can read outside $SCHEMA';
    END \$\$;
SQL
}

load() {
    echo "SET client_min_messages = warning;"
    echo "DROP SCHEMA IF EXISTS $SCHEMA CASCADE;"
    pg_dump -d "$DB" --schema="$SCHEMA" --no-owner --no-privileges
    # pg_dump empties the search path, so names below include their schema.
    cat "$ROLE_SQL"
    # The password is read inside the container, so it never leaves the server.
    echo "\\getenv password READER_PASSWORD"
    echo "ALTER ROLE $ROLE PASSWORD :'password';"
    echo "ANALYZE;"
    checks
}

# A database can't be created inside a transaction, so this comes first.
echo "SELECT 'CREATE DATABASE $DB' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$DB') \\gexec" |
    "$@" docker exec -i merchql-db psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres

echo "loading $SCHEMA from $DB"
load | "$@" docker exec -i merchql-db \
    psql -X -q -o /dev/null -v ON_ERROR_STOP=1 --single-transaction -U postgres -d "$DB"
echo "loaded, and checked against the original"
