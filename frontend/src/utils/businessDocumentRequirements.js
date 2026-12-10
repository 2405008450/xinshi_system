// 使用价格窗口同一份财务快照和版本，只替换本次编辑的单据需求。
export function businessDocumentPayload(row,key,value){
  const draft=JSON.parse(JSON.stringify(row.own_payload||row.payload))
  draft.settlement[key]=value
  if(key==='invoice_requirement_override')draft.settlement.invoice_required=value??draft.settlement.tax_basis==='incl_tax'
  const fields=['rates','settlement','settlement_adjustments','explanation','salary_basis','salary_pricing','salary_period','salary_multiplier','aggregate_children','additional_fees','workload_counts']
  return {revision:row.revision,aggregate_version:row.aggregate_version,...Object.fromEntries(fields.filter(field=>field in draft).map(field=>[field,draft[field]]))}
}
