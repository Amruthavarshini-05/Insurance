#!/usr/bin/env bash
# Stop processes started by scripts/run_local.sh (Redis is left running).
# Wrappers like npx/env start grandchildren (e.g. the real azurite-blob process), so the whole tree is stopped.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

kill_tree() {
  local pid=$1 child
  for child in $(pgrep -P "$pid" 2>/dev/null); do kill_tree "$child"; done
  kill "$pid" 2>/dev/null
}

for pidfile in "$ROOT"/.local/*.pid; do
  [ -e "$pidfile" ] || continue
  kill_tree "$(cat "$pidfile")" && echo "stopped $(basename "$pidfile" .pid)"
  rm -f "$pidfile"
done
# Anything still holding the platform's ports (e.g. started by an older version of this script)
for port in 8001 8002 8003 8004 8005 8006 8007 8008 8009 8010 8080 9000 10000 5173; do
  pid=$(lsof -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
  [ -n "$pid" ] && kill $pid 2>/dev/null && echo "freed port $port"
done
exit 0
