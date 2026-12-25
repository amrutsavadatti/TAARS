-- The role the application connects as. It owns no tables and cannot bypass
-- row-level security. The password is for local development only.
CREATE ROLE taars_app LOGIN PASSWORD 'taars_app'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
