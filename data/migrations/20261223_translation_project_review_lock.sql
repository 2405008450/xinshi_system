-- 仅调整笔译母单。创建、删除和显式设置译员仍在操作任何行之前获取核重锁。
-- 不带译员的普通 UPDATE 无需串行；有关联的项目仍须保护合并、撤销所用的整行快照。
DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgrelid = 'translation_project'::regclass AND NOT tgisinternal
          AND tgname = 'trg_talent_review_lock'
          AND tgfoid = 'lock_talent_duplicate_writes()'::regprocedure
    ) THEN
        RAISE EXCEPTION '缺少笔译项目人才核重锁，需先检查核重迁移';
    END IF;

    CREATE OR REPLACE FUNCTION guard_translation_project_review_update()
    RETURNS trigger LANGUAGE plpgsql AS $body$
    BEGIN
        -- 已取得行锁时不能反向等待持有核重锁的合并事务。交给项目保存的 55P03 重试。
        IF NOT pg_try_advisory_xact_lock(724092401) THEN
            RAISE EXCEPTION '译员关联正在核对，请稍后重试' USING ERRCODE = '55P03';
        END IF;
        RETURN NEW;
    END
    $body$;

    CREATE OR REPLACE TRIGGER trg_talent_review_lock
        BEFORE INSERT OR DELETE OR UPDATE OF translator_id ON translation_project
        FOR EACH STATEMENT EXECUTE FUNCTION lock_talent_duplicate_writes();

    CREATE OR REPLACE TRIGGER trg_translation_project_review_update
        BEFORE UPDATE ON translation_project FOR EACH ROW
        WHEN (OLD.translator_id IS NOT NULL OR NEW.translator_id IS NOT NULL)
        EXECUTE FUNCTION guard_translation_project_review_update();
END
$migration$;
