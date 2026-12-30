#!/bin/sh
set -eu

case "${CAREERPILOT_WORKER_KIND:?Set CAREERPILOT_WORKER_KIND}" in
  jobs)
    exec python -m app.data.ingest_jobs --loop
    ;;
  maintenance)
    exec python -m app.data.maintenance --loop
    ;;
  *)
    echo "Unsupported CAREERPILOT_WORKER_KIND." >&2
    exit 2
    ;;
esac
