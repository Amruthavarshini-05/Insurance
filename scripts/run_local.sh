#!/usr/bin/env bash
# Run the whole platform as local processes (no Docker): SQLite per service, real Redis Streams.
# Prereqs: Python 3.12+, Node 22+, redis-server, and `make setup` (creates .venv and installs npm deps).
# Blob storage: Azurite via npx (or your real account if AZURE_STORAGE_CONNECTION_STRING is set in .env).
# LLM: your Azure deployment from .env; MOCK_LLM=1 uses scripts/mock_llm.py instead (offline).
# Usage: scripts/run_local.sh        Stop: scripts/stop_local.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VENV="${VENV:-$ROOT/.venv}"
DATA="$ROOT/.local"
mkdir -p "$DATA/logs"

[ -f .env ] || python3 scripts/generate_env.py
# Load .env without overriding variables already set in the shell (so EMBEDDINGS=hash scripts/run_local.sh works)
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ''|'#'*) continue ;; esac
  key="${line%%=*}"; value="${line#*=}"
  if [ -z "$(printenv "$key")" ]; then export "$key=$value"; fi
done < .env
export REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
export BUSINESS_TZ=Asia/Kolkata

if ! redis-cli -u "$REDIS_URL" ping >/dev/null 2>&1; then
  redis-server --port 6379 --daemonize yes --dir "$DATA" --save "" >/dev/null
  echo "started redis-server"
fi

start() { # name, workdir, command...
  local name=$1 dir=$2; shift 2
  (cd "$dir" && nohup "$@" >"$DATA/logs/$name.log" 2>&1 & echo $! >"$DATA/$name.pid")
  echo "started $name (log: .local/logs/$name.log)"
}

py() { # name, port, extra env...
  local name=$1 port=$2; shift 2
  start "$name" "services/$name" env DATABASE_URL="sqlite:///$DATA/$name.db" "$@" \
    "$VENV/bin/uvicorn" --factory app.main:create_app --host 127.0.0.1 --port "$port"
}

AZURITE="DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"  # secret-scan: allow (public Azurite dev key)
if [ -z "${AZURE_STORAGE_CONNECTION_STRING:-}" ]; then
  start azurite "$ROOT" npx --yes --package=azurite@3 azurite-blob --silent --location "$DATA/azurite" --blobPort 10000 --skipApiVersionCheck
  export AZURE_STORAGE_CONNECTION_STRING="$AZURITE"
  sleep 3
fi
if [ "${MOCK_LLM:-0}" = "1" ]; then
  start mock-llm "$ROOT" python3 scripts/mock_llm.py --host 127.0.0.1 --port 9000
  export AZURE_AI_ENDPOINT=http://127.0.0.1:9000/v1 AZURE_AI_API_KEY=mock AZURE_AI_MODEL=mock-gpt-oss
fi

py auth-service 8001
py customer-service 8002
py premium-service 8004
py policy-service 8003 CUSTOMER_SERVICE_URL=http://127.0.0.1:8002 PREMIUM_SERVICE_URL=http://127.0.0.1:8004
py payment-service 8005 POLICY_SERVICE_URL=http://127.0.0.1:8003 PAYMENT_PROVIDER=mock
py document-service 8007 PREMIUM_SERVICE_URL=http://127.0.0.1:8004 TENANT_ID=acme-insurance \
  EMBEDDINGS="${EMBEDDINGS:-local}"
py admin-service 8008 POLICY_SERVICE_URL=http://127.0.0.1:8003 NOTIFICATION_SERVICE_URL=http://127.0.0.1:8006
py assistant-service 8009 DOCUMENT_SERVICE_URL=http://127.0.0.1:8007
py claims-service 8010 POLICY_SERVICE_URL=http://127.0.0.1:8003
start notification-service services/notification-service env PORT=8006 STORAGE=memory EMAIL_MODE=log node src/server.js
start api-gateway gateway env PORT=8080 \
  AUTH_SERVICE_URL=http://127.0.0.1:8001 CUSTOMER_SERVICE_URL=http://127.0.0.1:8002 \
  POLICY_SERVICE_URL=http://127.0.0.1:8003 PREMIUM_SERVICE_URL=http://127.0.0.1:8004 \
  PAYMENT_SERVICE_URL=http://127.0.0.1:8005 NOTIFICATION_SERVICE_URL=http://127.0.0.1:8006 \
  DOCUMENT_SERVICE_URL=http://127.0.0.1:8007 ADMIN_SERVICE_URL=http://127.0.0.1:8008 \
  ASSISTANT_SERVICE_URL=http://127.0.0.1:8009 CLAIMS_SERVICE_URL=http://127.0.0.1:8010 node src/server.js
start web web env GATEWAY_URL=http://127.0.0.1:8080 npx vite --host 127.0.0.1 --port 5173

echo
echo "Web app:  http://localhost:5173"
echo "Gateway:  http://localhost:8080   (Swagger per service: http://localhost:800X/docs)"
echo "Admin:    \$BOOTSTRAP_ADMIN_EMAIL / \$BOOTSTRAP_ADMIN_PASSWORD from .env"
echo "Smoke test: python3 scripts/smoke_test.py"
