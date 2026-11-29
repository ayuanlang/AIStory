#!/usr/bin/env bash
# Web process entrypoint for Render (4GB-class hosts).
# Always use a single async UvicornWorker unless WEB_CONCURRENCY is explicitly
# set to a positive integer; values above 1 are clamped to 1 on small hosts
# when FORCE_SINGLE_WEB_WORKER=1 (default).
set -euo pipefail

cd "$(dirname "$0")/.."

echo "[boot] schema migrations skipped; deployed schema already matches development"
python cleanup_llm_call_logs.py || echo "[WARN] cleanup_llm_call_logs.py failed, continuing"
echo "[boot] KIE data import is disabled during deploy"
export RUN_DB_BOOTSTRAP_ON_START="${RUN_DB_BOOTSTRAP_ON_START:-1}"
echo "[boot] RUN_DB_BOOTSTRAP_ON_START=${RUN_DB_BOOTSTRAP_ON_START}"

WORKERS="${WEB_CONCURRENCY:-1}"
if ! [[ "${WORKERS}" =~ ^[0-9]+$ ]] || [[ "${WORKERS}" -lt 1 ]]; then
  WORKERS=1
fi
# 4GB Render web: refuse multi-worker unless explicitly overridden.
if [[ "${FORCE_SINGLE_WEB_WORKER:-1}" == "1" ]] && [[ "${WORKERS}" -gt 1 ]]; then
  echo "[boot] clamping WEB_CONCURRENCY=${WORKERS} -> 1 (FORCE_SINGLE_WEB_WORKER=1)"
  WORKERS=1
fi
export WEB_CONCURRENCY="${WORKERS}"

# Single-worker recycle = full outage until the new UvicornWorker finishes boot.
# Default max-requests to 0 on 1-worker hosts; rely on runtime diag / Render memory.
MAX_REQUESTS="${GUNICORN_MAX_REQUESTS-}"
MAX_REQUESTS_JITTER="${GUNICORN_MAX_REQUESTS_JITTER-}"
if [[ -z "${MAX_REQUESTS}" ]]; then
  if [[ "${WORKERS}" -eq 1 ]]; then
    MAX_REQUESTS=0
    MAX_REQUESTS_JITTER="${MAX_REQUESTS_JITTER:-0}"
    echo "[boot] single worker: defaulting GUNICORN_MAX_REQUESTS=0 (avoid recycle outage)"
  else
    MAX_REQUESTS=300
    MAX_REQUESTS_JITTER="${MAX_REQUESTS_JITTER:-50}"
  fi
else
  MAX_REQUESTS_JITTER="${MAX_REQUESTS_JITTER:-50}"
fi
if [[ "${WORKERS}" -eq 1 ]] && [[ "${MAX_REQUESTS}" =~ ^[0-9]+$ ]] && [[ "${MAX_REQUESTS}" -gt 0 ]]; then
  echo "[boot] WARNING: workers=1 with max-requests=${MAX_REQUESTS}; each recycle briefly drops all traffic"
fi

echo "[boot] starting gunicorn on PORT=${PORT:-8000} workers=${WORKERS} max_requests=${MAX_REQUESTS}"
exec gunicorn app.main:app \
  -c gunicorn.conf.py \
  -k uvicorn.workers.UvicornWorker \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WORKERS}" \
  --timeout "${GUNICORN_TIMEOUT:-600}" \
  --graceful-timeout "${GUNICORN_GRACEFUL_TIMEOUT:-660}" \
  --keep-alive "${GUNICORN_KEEPALIVE:-15}" \
  --access-logfile - \
  --error-logfile - \
  --access-logformat '%(h)s %(l)s %(u)s [%(t)s] "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" req_time=%(D)sus pid=%(p)s' \
  --max-requests "${MAX_REQUESTS}" \
  --max-requests-jitter "${MAX_REQUESTS_JITTER}"
