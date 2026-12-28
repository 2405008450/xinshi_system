-- 在事务内执行。旧记录保留年度总数，月份未知时保持 NULL。
-- 整小时折算为 1/8 天，可由 double precision 精确表示，兼容旧服务的浮点加法。
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE public.home_office_annual_usage
    ADD COLUMN IF NOT EXISTS monthly_hours json;
DO $$
BEGIN
    IF EXISTS (SELECT FROM information_schema.columns
               WHERE table_schema='public' AND table_name='home_office_annual_usage'
                 AND column_name='used_days' AND data_type='integer') THEN
        ALTER TABLE public.home_office_annual_usage
            ALTER COLUMN used_days TYPE double precision USING used_days::double precision;
    END IF;
    -- 防止旧服务只更新年度数字而保留过期月份。
    IF NOT EXISTS (SELECT FROM pg_constraint
                   WHERE conrelid='public.home_office_annual_usage'::regclass
                     AND conname='ck_home_office_monthly_history') THEN
        ALTER TABLE public.home_office_annual_usage
        ADD CONSTRAINT ck_home_office_monthly_history CHECK (
            monthly_hours IS NULL OR (
                json_array_length(monthly_hours)=12
                AND monthly_hours::jsonb IS NOT DISTINCT FROM (history->-1->'monthly_hours')::jsonb
                AND used_days IS NOT DISTINCT FROM (history->-1->>'after')::double precision
            )
        );
    END IF;
END $$;
-- 回退前先备份新增明细。仅在没有按月记录且所有天数都是整数时执行以下操作。
-- ALTER TABLE public.home_office_annual_usage DROP CONSTRAINT ck_home_office_monthly_history,
-- DROP COLUMN monthly_hours, ALTER COLUMN used_days TYPE integer USING used_days::integer;
