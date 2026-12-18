// 打印使用独立文档，避免带出弹窗、筛选栏及全局应用样式。
export const statementPrintStyles=`
@page{size:A4 landscape;margin:14mm}body{font-family:'Microsoft YaHei',sans-serif;color:#222;margin:0;background:#fff}
.statement-paper{padding:0;box-sizing:border-box}.statement-paper h2,.statement-paper h3{text-align:center;margin:0 0 12px}.statement-paper h2{font-size:20px}.statement-paper h3{font-size:22px}
.statement-meta{display:flex;justify-content:space-between;margin:20px 0 12px}.statement-table-wrap{position:relative}
.statement-meta-customer{display:grid;gap:5px;min-width:0;overflow-wrap:anywhere}
.statement-meta{align-items:flex-end}.statement-meta-billing{display:grid;justify-items:end;gap:5px;text-align:right}.statement-table td[rowspan]{vertical-align:middle}
.statement-table{width:100%;border-collapse:collapse;font-size:10px;table-layout:fixed}.statement-table th,.statement-table td{border:1px solid #777;padding:8px 5px;text-align:center;overflow-wrap:anywhere;white-space:pre-wrap}
.statement-table .statement-date{white-space:nowrap;overflow-wrap:normal}
.statement-table thead{display:table-header-group;break-inside:avoid;page-break-inside:avoid;break-after:avoid;page-break-after:avoid}
.statement-table thead tr,.statement-table thead th{break-inside:avoid;page-break-inside:avoid;break-after:avoid;page-break-after:avoid}
.statement-table tbody tr{break-inside:avoid;page-break-inside:avoid}
.statement-table .statement-price-summary td{padding-block:6px;border-block-color:#d9dfe6;border-inline-color:transparent}
.statement-table .statement-price-summary td:first-child{border-left-color:#888}
.statement-table .statement-price-summary td:last-child{border-right-color:#888}
.statement-table .statement-price-label{text-align:right;padding-right:22px}
.statement-table .statement-price-value{text-align:right;font-variant-numeric:tabular-nums}
.statement-price-summary{break-before:avoid;page-break-before:avoid}
.statement-table-wrap{overflow:visible!important}
.statement-table thead,.statement-table thead tr,.statement-table thead th{position:static!important;transform:none!important;top:auto!important;bottom:auto!important}
.statement-table tfoot{display:table-row-group;font-weight:bold}.statement-table tfoot td{height:56px}.statement-total-summary{display:flex;justify-content:space-between;align-items:center;gap:12px}.statement-issue-date{font-size:9px;font-weight:400;color:#64748b;text-align:left}.statement-total-label{text-align:right!important;padding-right:20px!important;border-left:0!important;border-bottom:0!important}
[data-statement-system-meta]{display:none!important}
.statement-table .statement-total-footer{padding:0!important;border:0!important}.statement-footer-grid{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,3fr);min-height:56px}.statement-total-label{padding:8px}.statement-grand-total{padding:8px;border:1px solid #777;border-top:0;display:grid;align-content:center;overflow-wrap:anywhere}
.statement-stamp{position:absolute;z-index:2;width:135px;height:135px;object-fit:contain;left:45%;bottom:-18px;opacity:.85;mix-blend-mode:multiply;print-color-adjust:exact;-webkit-print-color-adjust:exact}
.statement-account{margin-top:32px;break-inside:avoid}.statement-account h4{font-size:15px;margin:0 0 14px}.statement-account p{margin:7px 0;font-size:13px}.personal-payment-image{display:block;max-width:180px;max-height:180px;object-fit:contain}.personal-account-prompt{border:0;padding:0;background:none;color:red;font:inherit}.statement-incomplete{font-size:11px;color:#9b3c15}tr{break-inside:avoid}
`
