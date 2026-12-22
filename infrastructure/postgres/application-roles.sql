SELECT format(
    '%s ROLE ccrc_migrator LOGIN PASSWORD %L',
    CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ccrc_migrator') THEN 'ALTER' ELSE 'CREATE' END,
    :'migration_password'
)
\gexec

SELECT format(
    '%s ROLE ccrc_app LOGIN PASSWORD %L',
    CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ccrc_app') THEN 'ALTER' ELSE 'CREATE' END,
    :'app_password'
)
\gexec

SELECT current_database() AS database_name
\gset

GRANT CONNECT ON DATABASE :"database_name" TO ccrc_migrator, ccrc_app;
ALTER SCHEMA public OWNER TO ccrc_migrator;
GRANT USAGE ON SCHEMA public TO ccrc_app;
GRANT CREATE ON SCHEMA public TO ccrc_migrator;

DO $$
DECLARE
    object_record record;
BEGIN
    FOR object_record IN
        SELECT schemaname, tablename
        FROM pg_tables
        WHERE schemaname = 'public'
    LOOP
        EXECUTE format('ALTER TABLE %I.%I OWNER TO ccrc_migrator', object_record.schemaname, object_record.tablename);
    END LOOP;

    FOR object_record IN
        SELECT sequence_schema, sequence_name
        FROM information_schema.sequences
        WHERE sequence_schema = 'public'
    LOOP
        EXECUTE format('ALTER SEQUENCE %I.%I OWNER TO ccrc_migrator', object_record.sequence_schema, object_record.sequence_name);
    END LOOP;
END
$$;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ccrc_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO ccrc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE ccrc_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ccrc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE ccrc_migrator IN SCHEMA public
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO ccrc_app;