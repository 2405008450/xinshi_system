#!/usr/bin/env bash
# 分批清理过期的普通聊天通知（仅清理 discussion_chat / annotation_project_chat / project_chat / direct_chat），
# 绝对不清理 @提及(*_mention)、入群邀请(*_invite) 及业务/系统通知。
# 默认保留最近 7 天，每批删除 10,000 条，避免长事务与锁竞争。
set -euo pipefail

CONTAINER="${PG_CONTAINER:-xinshi_prod_postgres}"
DB_USER="${PG_USER:-postgres}"
DB_NAME="${PG_DB:-xinshi_system}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
BATCH_SIZE="${BATCH_SIZE:-10000}"
DRY_RUN="${DRY_RUN:-0}"

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --days=*) RETENTION_DAYS="${arg#*=}" ;;
    --batch=*) BATCH_SIZE="${arg#*=}" ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

ts() {
  TZ="Asia/Hong_Kong" date "+%Y-%m-%dT%H:%M:%S+08:00"
}

run_psql() {
  docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -c "$1"
}

echo "[$(ts)] cleanup_expired_chat_notifications start container=$CONTAINER db=$DB_NAME retention_days=$RETENTION_DAYS batch_size=$BATCH_SIZE dry_run=$DRY_RUN"

pending=$(run_psql "
  SELECT count(*) FROM app_notification
  WHERE notification_type IN ('discussion_chat', 'annotation_project_chat', 'project_chat', 'direct_chat')
    AND created_at < now() - interval '${RETENTION_DAYS} days';
")
echo "[$(ts)] pending_count=${pending:-0}"

if [ "$DRY_RUN" = "1" ]; then
  echo "[$(ts)] dry-run finished, no rows deleted."
  exit 0
fi

total_deleted=0
batch=0
while true; do
  batch=$((batch + 1))
  deleted=$(run_psql "
    WITH doomed AS (
      SELECT id FROM app_notification
      WHERE notification_type IN ('discussion_chat', 'annotation_project_chat', 'project_chat', 'direct_chat')
        AND created_at < now() - interval '${RETENTION_DAYS} days'
      LIMIT ${BATCH_SIZE}
    )
    DELETE FROM app_notification n
    USING doomed d
    WHERE n.id = d.id;
  " | awk '{print $2}')
  deleted=${deleted:-0}
  total_deleted=$((total_deleted + deleted))
  if [ "$deleted" -eq 0 ]; then
    break
  fi
  sleep 0.1
done

if [ "$total_deleted" -gt 0 ]; then
  docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -q -c "VACUUM ANALYZE app_notification;"
  docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -q -c "VACUUM ANALYZE chat_mention_notification_target;"
fi

echo "[$(ts)] cleanup_expired_chat_notifications done batches=$batch total_deleted=$total_deleted"
