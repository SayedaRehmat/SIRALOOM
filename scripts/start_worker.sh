#!/usr/bin/env sh
set -eu

# Migrations are owned by the API/release step. Each worker pool consumes only
# the queue assigned to its immutable BCFtools/HTSlib image profile.
#
# Two groups of places in one service. Analyses can take hours; if they shared their places with everything else, two
# genomes would hold up the check of an upload, reports, result delivery and gene ranking until they end.
QUEUES="${CELERY_QUEUES:-celery,bioinformatics.bcftools.1_25}"
LONG=""; SHORT=""
OLD_IFS="$IFS"; IFS=","
for queue in $QUEUES; do
  case "$queue" in
    bioinformatics.*.files) SHORT="$SHORT,$queue" ;;
    bioinformatics.*) LONG="$LONG,$queue"; SHORT="$SHORT,$queue.files" ;;
    *) SHORT="$SHORT,$queue" ;;
  esac
done
IFS="$OLD_IFS"; LONG="${LONG#,}"; SHORT="${SHORT#,}"

run() { # name, places, queues
  celery -A backend.app.infrastructure.queue.celery_app.celery_app worker \
    --hostname="$1@%h" --loglevel="${CELERY_LOG_LEVEL:-INFO}" --concurrency="$2" --queues="$3" &
}
PIDS=""
if [ -n "$LONG" ]; then run analyses "${CELERY_CONCURRENCY:-2}" "$LONG"; PIDS="$!"; fi
run jobs "${CELERY_SHORT_JOBS:-2}" "$SHORT"; PIDS="$PIDS $!"

stop() {
  trap - TERM INT
  for pid in $PIDS; do kill -TERM "$pid" 2>/dev/null || true; done
  wait
  exit "$1"
}
trap 'stop 0' TERM INT
# If one of them ends, the service ends too and is started again by Docker, Kubernetes or the Apptainer supervisor.
while :; do
  for pid in $PIDS; do kill -0 "$pid" 2>/dev/null || stop 1; done
  sleep 5 & wait $! || true
done
