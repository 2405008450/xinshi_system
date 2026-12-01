export const INVOICE_PRIORITY_NOTICE = '开票主体选择：在实际业务、合同、收款及税务要求均允许的前提下，优先考虑上海分公司，其次深圳分公司，最后广州总公司。具体主体请由财务确认。'
export const isInvoiceWindowTitle = title => /发票|开票/.test(String(title || '')) && !/帮助|设置|接收人/.test(String(title || ''))
