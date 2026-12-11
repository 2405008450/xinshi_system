-- 2026-12-11: 为 app_notification 补充高频轮询与未读统计复合索引，消除全表并行顺序扫描。
-- 注意：CREATE INDEX CONCURRENTLY 需在非事务块（autocommit）模式下逐条执行。

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_app_notification_recipient_created
    ON app_notification (recipient_user_id, created_at DESC, id DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_app_notification_recipient_type_created
    ON app_notification (recipient_user_id, notification_type, created_at DESC, id DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_app_notification_recipient_unread
    ON app_notification (recipient_user_id, notification_type, created_at DESC, id DESC)
    WHERE is_read = false;

ANALYZE app_notification;
