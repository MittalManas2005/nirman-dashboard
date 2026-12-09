#!/bin/sh
# Container entrypoint: migrate, seed reference data, optionally load the synthetic demo once, serve.
set -e
cd /app/backend
python -m app.cli migrate
python -m app.cli seed-reference
if [ "${SEED_DEMO:-0}" = "1" ]; then
  # runs alongside the server so the app is reachable while the demo data loads (a few minutes)
  sh /app/deploy/seed_demo.sh > /tmp/seed_demo.log 2>&1 &
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
