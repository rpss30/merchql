#!/usr/bin/env bash
# Build the Amazon US database from the two CSV files in data/raw/amazon_us.
# Connection settings come from the standard PG* environment variables.
# Everything runs in one transaction, so a failed build leaves the old data alone.
set -euo pipefail

cd "$(dirname "$0")/.."
DB=merchql_amazon
export PGOPTIONS="${PGOPTIONS:-} -c client_min_messages=warning"

if ! psql -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1; then
    echo "creating database $DB"
    createdb "$DB"
fi

psql -X -q -v ON_ERROR_STOP=1 --single-transaction -d "$DB" \
    -f sql/amazon_us/01_tables.sql \
    -f sql/amazon_us/02_reader_role.sql \
    -f sql/amazon_us/03_checks.sql
echo "built $DB"
