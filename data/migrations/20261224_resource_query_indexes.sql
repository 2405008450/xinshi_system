-- PostgreSQL 手工按需执行。使用自动提交，禁止包在 BEGIN/COMMIT 中。
-- 上线前检查等价索引、剩余空间和写入负载，失败重试前检查 pg_index.indisvalid。
-- 开拓列表和每日按人汇总
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_dev_record_page
    ON resource_development_record (work_date DESC, updated_at DESC, id DESC);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_dev_record_owner_day
    ON resource_development_record (owner_id, work_date);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_dev_record_name_page
    ON resource_development_record (lower(trim(full_name)), work_date DESC, updated_at DESC, id DESC);

-- 人才分页和开拓入库查重。表达式与 duplicates 的 PostgreSQL 分支保持一致。
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_person_updated_page
    ON resource_person (updated_at DESC, id DESC);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_person_lookup_name
    ON resource_person (lower(trim(full_name)));
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_person_lookup_wechat
    ON resource_person (lower(trim(wechat)));
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_person_lookup_phone
    ON resource_person (regexp_replace(primary_phone, '\D', '', 'g'));
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_person_lookup_secondary_phone
    ON resource_person (regexp_replace(secondary_phone, '\D', '', 'g'));
