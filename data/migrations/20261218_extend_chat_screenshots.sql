-- PostgreSQL。经授权、备份并切换全部写入端后手动执行。只延长仍有效的旧 30 天聊天截图。
BEGIN;
SET LOCAL TIME ZONE 'Asia/Hong_Kong';
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

-- 旧版先计算到期时间，再由 ORM 填写创建时间，允许两次取时有一分钟偏差。
UPDATE editor_screenshot
SET expires_at = created_at + INTERVAL '90 days'
WHERE retention_kind = 'chat'
  AND blob_sha256 IS NOT NULL
  AND expires_at > CURRENT_TIMESTAMP
  AND expires_at - created_at BETWEEN INTERVAL '719 hours 59 minutes'
                                 AND INTERVAL '720 hours 1 minute';
COMMIT;
