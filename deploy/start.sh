#!/bin/sh
# First start: copy paper-mode settings onto the data volume. Later edits there are kept.
set -eu
: "${AKHAND_API_TOKEN:?set AKHAND_API_TOKEN (32+ characters) in the service variables}"
mkdir -p "$AKHAND_DATA_DIR"
if [ ! -f "$AKHAND_DATA_DIR/settings.json" ]; then
  cp /app/deploy/settings.paper.json "$AKHAND_DATA_DIR/settings.json"
fi
exec uvicorn --factory akhand_arth.api:from_env --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips='*'
