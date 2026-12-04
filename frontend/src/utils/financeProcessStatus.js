const filled=value=>value!==null&&value!==undefined&&value!==''
export function financeProcessCompletion(row,module){
  if(module==='translation')return {workload:row.ledgerWordCountFilled===true,price:row.ledgerUnitPriceFilled===true}
  const payload=row.payload||{},setting=payload.settlement||{}
  if(row.price_aggregate&&row.children?.length){const children=row.children.map(child=>financeProcessCompletion(child,module));return {workload:children.every(child=>child.workload),price:children.every(child=>child.price)}}
  if(setting.pricing_mode==='fixed')return {workload:true,price:(payload.fixed_totals||[]).some(line=>filled(line.amount))||Object.values(row.billing_totals||{}).some(filled)}
  const rates=payload.rates||[]
  const price=rates.length>0&&rates.every(line=>module==='recruitment'&&payload.salary_pricing?filled(payload.salary_basis)&&filled(payload.salary_multiplier):[line.amount,line.tax_prices?.unit_price_excl_tax,line.tax_prices?.unit_price_incl_tax].some(filled))
  return {workload:rates.length>0&&rates.every(line=>filled(line.quantity)),price}
}
