#!/bin/sh
# Database-per-service, idempotent: creates any missing login role and database. Runs on EVERY `docker compose up`
# (service db-init), so services added later (e.g. assistant) get their database on an existing volume too.
# Requires: PGHOST, PGUSER, PGPASSWORD (superuser) and <SERVICE>_DB_PASSWORD for each service.
set -eu

for svc in auth customer policy premium payment notification document admin assistant claims; do
  var="$(echo "${svc}" | tr '[:lower:]' '[:upper:]')_DB_PASSWORD"
  password="$(printenv "${var}" || true)"
  if [ -z "${password}" ]; then
    echo "skip ${svc}: ${var} not set"
    continue
  fi
  psql -v ON_ERROR_STOP=1 -q --dbname postgres --set=role="${svc}_svc" --set=db="${svc}_db" --set=pw="${password}" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'role', :'pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'role', :'pw') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'role')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SQL
  echo "ok ${svc}_db"
done
