-- 用实际 CHECK 表达式验证状态，无需插入、修改或锁定业务记录。
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
DO $$
DECLARE
    predicate text;
    sample record;
    accepted boolean;
BEGIN
    SELECT pg_get_expr(conbin, conrelid) INTO STRICT predicate
    FROM pg_constraint
    WHERE conrelid = 'public.finance_record'::regclass
      AND conname = 'finance_record_invoice_status_check'
      AND contype = 'c' AND convalidated;

    FOR sample IN
        SELECT unnest(ARRAY['unissued', 'partial', 'issued', 'voided', 'red_credited',
                            'closed_mixed', 'reissued_void', 'reissued_red',
                            'reissued_void:2', 'reissued_red:9', 'reissued_red:10',
                            'reissued_void:21']) AS status, true AS expected
        UNION ALL
        SELECT unnest(ARRAY['', 'unknown', 'issued:2', 'red_credited:2', 'reissued_void:0',
                            'reissued_red:1', 'reissued_void:02', 'reissued_red:',
                            'reissued_void:-2', 'reissued_red:2x']), false
    LOOP
        EXECUTE format('SELECT (%s) FROM (SELECT $1::varchar(20) AS invoice_status) s', predicate)
            INTO accepted USING sample.status;
        IF accepted IS DISTINCT FROM sample.expected THEN
            RAISE EXCEPTION 'Unexpected finance_record.invoice_status validation for %', sample.status;
        END IF;
    END LOOP;
END $$;
ROLLBACK;
