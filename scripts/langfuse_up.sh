#!/usr/bin/env bash
# A self-hosted Langfuse on this machine (traces and evaluation scores). No cloud account and no sign-up.
#   bash scripts/langfuse_up.sh          # start; prints the address and where the password is
#   bash scripts/langfuse_up.sh down     # stop and delete its data
# Needs Docker and about 5 GB of memory. It uses Langfuse's own compose file at a pinned release.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=4.106.0
DIR=.local/langfuse
mkdir -p "$DIR"
[ -f "$DIR/docker-compose.yml" ] || curl -fsSL -o "$DIR/docker-compose.yml" \
  "https://raw.githubusercontent.com/langfuse/langfuse/v$TAG/docker-compose.yml"

if [ ! -f "$DIR/.env" ]; then # random values, made here, never committed (.local/ is ignored)
  rand() { python3 -c 'import secrets; print(secrets.token_hex(32))'; }
  umask 077
  DB=$(rand) MINIO=$(rand) # the object store has one password under several names
  cat > "$DIR/.env" <<ENV
LANGFUSE_IMAGE_TAG=$TAG
TELEMETRY_ENABLED=false
NEXTAUTH_SECRET=$(rand)
SALT=$(rand)
ENCRYPTION_KEY=$(rand)
POSTGRES_PASSWORD=$DB
DATABASE_URL=postgresql://postgres:$DB@postgres:5432/postgres
CLICKHOUSE_PASSWORD=$(rand)
REDIS_AUTH=$(rand)
MINIO_ROOT_PASSWORD=$MINIO
LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY=$MINIO
LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY=$MINIO
LANGFUSE_S3_BATCH_EXPORT_SECRET_ACCESS_KEY=$MINIO
LANGFUSE_INIT_ORG_ID=local
LANGFUSE_INIT_PROJECT_ID=provenant
LANGFUSE_INIT_PROJECT_PUBLIC_KEY=pk-lf-$(rand)
LANGFUSE_INIT_PROJECT_SECRET_KEY=sk-lf-$(rand)
LANGFUSE_INIT_USER_EMAIL=local@example.invalid
LANGFUSE_INIT_USER_NAME=local
LANGFUSE_INIT_USER_PASSWORD=$(rand)
ENV
fi

compose() { docker compose -p langfuse --env-file "$DIR/.env" -f "$DIR/docker-compose.yml" -f observability/langfuse.override.yml "$@"; }
if [ "${1:-up}" = down ]; then compose down -v; exit 0; fi
compose up -d langfuse-web langfuse-worker
for _ in $(seq 120); do curl -sf http://127.0.0.1:3000/api/public/health >/dev/null && break; sleep 3; done
curl -sf http://127.0.0.1:3000/api/public/health >/dev/null || { compose logs --tail 30 langfuse-web; exit 1; }
echo "Langfuse: http://127.0.0.1:3000  (user local@example.invalid, password in $DIR/.env)"
echo "Send the results:  python scripts/langfuse_export.py"
