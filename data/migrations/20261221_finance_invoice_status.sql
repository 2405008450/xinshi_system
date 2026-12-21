-- PostgreSQL 手动迁移。保留原有状态，允许作废、红冲、混合关闭及重开。
-- 首次重开不带序号，第二次起带 :2、:3 等序号。与 invoice_status.InvoiceStatus 保持一致。
BEGIN;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE public.finance_record
    DROP CONSTRAINT IF EXISTS finance_record_invoice_status_check,
    ADD CONSTRAINT finance_record_invoice_status_check CHECK (
        invoice_status IN ('unissued', 'partial', 'issued', 'voided', 'red_credited', 'closed_mixed')
        OR invoice_status ~ '^reissued_(void|red)(:([2-9]|[1-9][0-9]+))?$'
    );

COMMIT;
