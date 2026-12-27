-- Gives the AI Gateway its own database and user in the Corporation's Postgres (ADR 0016).
--
-- psql runs this as the administrator every time the Corporation starts, so it also works on a
-- database that already holds Orders, and a new password in the file takes effect.
-- GATEWAY_DATABASE_PASSWORD_FILE names the file with the AI Gateway's Database password.
\set ON_ERROR_STOP on
\set password `cat "$GATEWAY_DATABASE_PASSWORD_FILE"`

SELECT 'CREATE ROLE gateway LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gateway') \gexec
ALTER ROLE gateway PASSWORD :'password';

SELECT 'CREATE DATABASE gateway OWNER gateway'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'gateway') \gexec
REVOKE CONNECT ON DATABASE gateway FROM PUBLIC;

-- The Publisher's tables are in the `postgres` database, which the AI Gateway cannot enter.
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
