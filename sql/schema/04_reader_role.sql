-- Read-only role for the MCP server. It can read the five mart tables and
-- nothing else; anything not granted here is refused.
-- Runs on every build because rebuilding mart drops the tables and their grants.

-- Roles belong to the whole server, not one database, so this one survives a
-- rebuild. Create it only if it is missing.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'merchql_reader') THEN
        CREATE ROLE merchql_reader LOGIN;
    END IF;
END
$$;

-- :"DBNAME" is filled in by psql with the database being built.
GRANT CONNECT ON DATABASE :"DBNAME" TO merchql_reader;
GRANT USAGE ON SCHEMA mart TO merchql_reader;
GRANT SELECT ON
    mart.fact_sales,
    mart.dim_date,
    mart.dim_product,
    mart.dim_customer,
    mart.dim_country
TO merchql_reader;

-- Every visitor's queries run as this one role, and Postgres lets a role see and
-- cancel its own sessions. Without this, one query could read or stop another.
-- Superusers are not affected.
REVOKE EXECUTE ON FUNCTION pg_cancel_backend(integer) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION pg_terminate_backend(integer, bigint) FROM PUBLIC;
-- pg_stat_activity and similar views read these functions, so this blocks both.
REVOKE EXECUTE ON FUNCTION pg_stat_get_activity(integer) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION pg_stat_get_backend_activity(integer) FROM PUBLIC;
