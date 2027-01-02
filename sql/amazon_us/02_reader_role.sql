-- Read-only role for the MCP server on this warehouse. It can read the two
-- market tables and nothing else. The shop's role gets no access here.
-- Runs on every build because rebuilding drops the tables and their grants.

-- Roles belong to the whole server, not one database, so create it only once.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'merchql_amazon_reader') THEN
        CREATE ROLE merchql_amazon_reader LOGIN;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE :"DBNAME" TO merchql_amazon_reader;
GRANT USAGE ON SCHEMA market TO merchql_amazon_reader;
GRANT SELECT ON market.products, market.daily_prices TO merchql_amazon_reader;

-- These permissions are set per database, so the shop's don't carry over.
-- They stop one query from reading or cancelling another.
REVOKE EXECUTE ON FUNCTION pg_cancel_backend(integer) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION pg_terminate_backend(integer, bigint) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION pg_stat_get_activity(integer) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION pg_stat_get_backend_activity(integer) FROM PUBLIC;
