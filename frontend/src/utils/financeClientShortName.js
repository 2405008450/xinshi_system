// 查账追账只展示客户简称，不回退为客户全称。
export function financeClientShortName(row={}) {
 return row.client_short_name||row.clientShortName||row.short_name||row.items?.[0]?.client_short_name||row.items?.[0]?.clientShortName||'—'
}
