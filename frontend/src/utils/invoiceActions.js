export function invoiceActionLabel(state,opened){return opened?'收起发票':state==='issued'?'打开发票':'开具'}
export function invoiceActionMuted(state){return ['unissued','not_required'].includes(state)}
export function invoiceTargetInRows(rows,id){return Boolean(id)&&(rows||[]).some(row=>String(row.id)===String(id)||invoiceTargetInRows(row.children,id))}
