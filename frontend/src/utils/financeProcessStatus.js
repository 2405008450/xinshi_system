import {normalizeWordCountMatrix,WORD_COUNT_METRICS} from './wordCountMatrix.js'
const filled=value=>value!==null&&value!==undefined&&value!==''
export function financeProcessCompletion(row,module){
  const children=row.children||[]
  const own=financeProcessOwnCompletion(row,module)
  if(!children.length)return own
  const values=children.map(child=>financeProcessCompletion(child,module))
  const aggregate=row.price_aggregate??row.priceAggregate
  return {workload:(aggregate||own.workload)&&values.every(child=>child.workload),price:(aggregate||own.price)&&values.every(child=>child.price)}
}
export function financeProcessOwnCompletion(row,module){
  if(module==='translation'){
    const matrix=row.wordCountMatrix??row.word_count_matrix??{}
    const workload=row.ledgerWordCountFilled??row.ledger_word_count_filled
    const price=row.ledgerUnitPriceFilled??row.ledger_unit_price_filled
    const prices=row.prices||[]
    const fixed=(row.pricingMode??row.pricing_mode)==='fixed'
    const matrixFilled=['company','customer'].some(dimension=>Object.values(matrix[dimension]||{}).some(filled))
    const priceFilled=prices.length?prices.every(item=>[item.amount,item.taxPrices?.unitPriceExclTax,item.taxPrices?.unitPriceInclTax,item.tax_prices?.unit_price_excl_tax,item.tax_prices?.unit_price_incl_tax].some(filled)):filled(row.amount)
    return {workload:workload==null?matrixFilled:workload===true,price:fixed|| (price==null?priceFilled:price===true)}
  }
  const payload=row.payload||{},setting=payload.settlement||{}
  if(setting.pricing_mode==='fixed')return {workload:true,price:(payload.fixed_totals||[]).some(line=>filled(line.amount))||Object.values(row.billing_totals||{}).some(filled)}
  const rates=payload.rates||[]
  const price=rates.length>0&&rates.every(line=>module==='recruitment'&&payload.salary_pricing?filled((line.salary_group?line:payload).salary_basis)&&filled((line.salary_group?line:payload).salary_multiplier):[line.amount,line.tax_prices?.unit_price_excl_tax,line.tax_prices?.unit_price_incl_tax].some(filled))
  return {workload:rates.length>0&&rates.every(line=>filled(line.quantity)),price}
}

export function normalizeFinanceProcessRows(rows,module,decorate=row=>row){
  const seen=new Set()
  function visit(raw,parent){
    if(!raw.id||seen.has(raw.id))return null
    seen.add(raw.id)
    const rootId=raw.rootId||raw.root_id||parent?.rootId||raw.id
    const row={...raw,rootId,root_id:rootId,order_no:raw.order_no||raw.orderNo||'',project_name:raw.project_name||raw.projectName||'',
      client_short_name:raw.client_short_name||raw.clientShortName||parent?.client_short_name||'',
      client_id:raw.client_id||raw.clientId||parent?.client_id,
      manager_name:raw.client_manager_name||raw.clientManagerName||raw.client_manager||raw.clientManager||parent?.manager_name||'未分配',
      billing_month:raw.billing_month||raw.billingMonth||parent?.billing_month,
      children:[]}
    row.quotation_required=raw.quotationRequired??raw.quotation_required??raw.payload?.settlement?.quotation_required??parent?.quotation_required
    row.statement_requirement=raw.statementRequired??raw.statement_required??raw.payload?.settlement?.statement_required??parent?.statement_requirement
    row.tax_mode=raw.billingTaxMode??raw.billing_tax_mode??raw.unifiedBillingTaxMode??raw.unified_billing_tax_mode??raw.payload?.settlement?.tax_basis
    if(!row.tax_mode&&(raw.fixedPricingFrom||raw.fixed_pricing_from||parent?.unifiedBillingTaxMode||parent?.unified_billing_tax_mode))row.tax_mode=parent?.tax_mode
    row.children=(raw.children||[]).map(child=>visit(child,row)).filter(Boolean)
    row.completion=financeProcessCompletion(row,module)
    row.directionFilled=financeProcessDirectionFilled(row)
    row.requirements={quotation:typeof row.quotation_required==='boolean',statementRequirement:typeof row.statement_requirement==='boolean',tax:['incl_tax','excl_tax'].includes(row.tax_mode)}
    row.missingChildren={workload:[],price:[],direction:[],quotation:[],statementRequirement:[],tax:[]}
    for(const field of ['workload','price','direction','quotation','statementRequirement','tax']){
      const missing=[]
      for(const child of row.children){
        const aggregate=(child.price_aggregate??child.priceAggregate)&&child.children.length
        if(field==='direction'?!financeProcessDirectionFilled(child):['quotation','statementRequirement','tax'].includes(field)?!child.requirements[field]:!aggregate&&!financeProcessOwnCompletion(child,module)[field])missing.push(child)
        missing.push(...child.missingChildren[field])
      }
      const declared=raw.missingChildOrders??raw.missing_child_orders
      const declaredNumbers=new Set(declared?.[{workload:'wordCount',price:'unitPrice',direction:'languagePair'}[field]]||declared?.[{workload:'word_count',price:'unit_price',direction:'language_pair'}[field]]||[])
      if(declaredNumbers.size){
        const add=node=>{if(declaredNumbers.has(node.order_no)){missing.push(node);if(field==='direction')node.directionFilled=false;else if(['workload','price'].includes(field))node.completion[field]=false;}node.children.forEach(add)}
        row.children.forEach(add)
      }
      row.missingChildren[field]=[...new Map(missing.map(child=>[child.id,child])).values()]
      if(row.missingChildren[field].length){if(field==='direction')row.directionFilled=false;else if(['quotation','statementRequirement','tax'].includes(field))row.requirements[field]=false;else row.completion[field]=false}
    }
    row.workloadIssues=financeWorkloadConsistency(row,module)
    return decorate(row,parent)
  }
  return rows.map(row=>visit(row,null)).filter(Boolean)
}

const metricLabels=Object.fromEntries(WORD_COUNT_METRICS.map(metric=>[metric.key,metric.label]))
const metricAliases={'字':'words','字数':'words','字符':'characters_no_spaces','字符数':'characters_no_spaces','页':'pages','份':'documents','分钟':'minutes','小时':'hours','人':'people'}
const metricKey=value=>metricAliases[value]||String(value||'').replace(/[A-Z]/g,letter=>'_'+letter.toLowerCase())
export function financeWorkloadProfile(row,module){
  const prices=module==='translation'?row.prices||[]:row.payload?.rates||[]
  const matrix=normalizeWordCountMatrix(row.wordCountMatrix??row.word_count_matrix??{})
  const units=new Set()
  for(const price of prices){
    let metric=price.quantityMetric??price.quantity_metric??price.metric??price.unit??''
    if(String(metric).startsWith('company_'))metric=String(metric).slice(8)
    if(String(metric).startsWith('customer_auto:'))metric=String(metric).split(':')[1]
    if(metric==='customer_auto'){
      for(const dimension of ['customer','company']){
        metric=WORD_COUNT_METRICS.find(item=>filled(matrix[dimension]?.[item.key]))?.key||''
        if(metric)break
      }
    }
    if(metric)units.add(metricKey(metric))
  }
  if(!prices.length&&filled(row.amount)&&row.metric)units.add(metricKey(row.metric))
  const statistics=new Set()
  for(const dimension of ['company','customer'])for(const [metric,value] of Object.entries(matrix[dimension]||{}))if(filled(value))statistics.add(dimension+':'+metric)
  if(module!=='translation'&&!statistics.size)for(const price of prices)if(filled(price.quantity)&&price.unit)statistics.add('quantity:'+metricKey(price.unit))
  const label=key=>metricLabels[key]||key
  return {units:[...units],statistics:[...statistics],unitLabel:[...units].map(label).join('、')||'未选择',
    statisticsLabel:[...statistics].map(key=>{const [dimension,metric]=key.split(':');return ({company:'我司',customer:'客户',quantity:'数量'})[dimension]+' · '+label(metric)}).join('；')||'未填写'}
}
export function financeWorkloadConsistency(row,module){
  const children=row.children||[],issues=[]
  if(children.length>1){
    const profiles=children.map(child=>({row:child,...financeWorkloadProfile(child,module)}))
    for(const [key,reason] of [['units','选用单位没有共同项'],['statistics','统计口径没有共同项']]){
      // 空值单独通过“未填写”处理；只比较已登记口径的同级子订单。
      const known=profiles.filter(profile=>profile[key].length)
      if(known.length>1){
        const common=known[0][key].filter(value=>known.every(profile=>profile[key].includes(value)))
        const same=known.every(profile=>profile[key].length===known[0][key].length&&profile[key].every(value=>known[0][key].includes(value)))
        if(!same){const match=common.length?'partial':'none';issues.push({parentId:row.id,parentOrderNo:row.order_no||row.orderNo,kind:key,match,common,reason:match==='partial'?'存在共同项，但填写口径未完全相同':reason,orders:known})}
      }
    }
  }
  for(const child of children)issues.push(...(child.workloadIssues||financeWorkloadConsistency(child,module)))
  return issues
}

export function financeProcessSearchFields(row){return [row.order_no,row.project_name,row.client_name,row.manager_name,...(row.children||[]).flatMap(financeProcessSearchFields)]}


export function financeProcessDirectionFilled(row){
  const pair=row.languagePair??row.language_pair??row.language_direction??''
  if(typeof pair==='string'&&pair.trim()&&!['-','—'].includes(pair.trim()))return true
  if((row.directions||row.language_directions||[]).some(item=>item.label||(item.language_labels||[]).length>1||(item.source_language_id&&item.target_language_id)))return true
  const source=row.sourceLanguageId??row.source_language_id,target=row.targetLanguageId??row.target_language_id
  if(source&&target)return true
  return (row.payload?.rates||[]).some(rate=>(rate.source_language_id||rate.sourceLanguageId)&&(rate.target_language_id||rate.targetLanguageId)||String(rate.language_pair||rate.languagePair||'').trim())
}
export function financeWorkloadMatch(row,kind,match){
  if(!match)return true
  const issues=(row.workloadIssues||[]).filter(issue=>issue.kind===kind)
  return match==='same'?!issues.length:issues.some(issue=>issue.match===match)
}

// 税价分别核对；多行及下级汇总必须全部填写对应税价，零值有效。
export function financeProcessTaxPriceCompletion(row,module){
  const children=row.children||[]
  const payload=row.payload||{},settings=payload.settlement||{}
  const aggregate=row.price_aggregate??row.priceAggregate??payload.aggregate_children
  if(aggregate&&children.length){
    const states=children.map(child=>financeProcessTaxPriceCompletion(child,module))
    return {incl_tax:states.every(s=>s.incl_tax),excl_tax:states.every(s=>s.excl_tax)}
  }
  const fixed=(row.pricingMode??row.pricing_mode??settings.pricing_mode)==='fixed'
  const lines=module==='translation'?(fixed?[{taxPrices:{totalExclTax:row.adjustedTotal,totalInclTax:row.adjustedTotalInclTax}}]:row.prices||[]):fixed?payload.fixed_totals||[]:payload.rates||[]
  const basis=row.billingTaxMode??row.billing_tax_mode??settings.tax_basis
  const complete=tax=>lines.length>0&&lines.every(line=>{
    const prices=line.taxPrices||line.tax_prices||{}
    const incl=tax==='incl_tax'
    const key=fixed?(incl?'totalInclTax':'totalExclTax'):(incl?'unitPriceInclTax':'unitPriceExclTax')
    const snake=fixed?(incl?'total_incl_tax':'total_excl_tax'):(incl?'unit_price_incl_tax':'unit_price_excl_tax')
    if(filled(prices[key]??prices[snake]))return true
    const explicit=['unitPriceInclTax','unitPriceExclTax','unit_price_incl_tax','unit_price_excl_tax','totalInclTax','totalExclTax','total_incl_tax','total_excl_tax'].some(k=>filled(prices[k]))
    if(explicit||basis!==tax)return false
    if(module==='recruitment'&&payload.salary_pricing){const salary=line.salary_group?line:payload;return filled(salary.salary_basis)&&filled(salary.salary_multiplier)}
    return filled(line.amount)
  })
  let state={incl_tax:complete('incl_tax'),excl_tax:complete('excl_tax')}
  if(children.length){const childStates=children.map(child=>financeProcessTaxPriceCompletion(child,module));state={incl_tax:state.incl_tax&&childStates.every(s=>s.incl_tax),excl_tax:state.excl_tax&&childStates.every(s=>s.excl_tax)}}
  return state
}
export function financeProcessPriceMatch(row,module,filter){
  if(!filter)return true
  if(filter==='filled')return row.completion?.price===true
  const state=financeProcessTaxPriceCompletion(row,module)
  if(filter==='both')return state.incl_tax&&state.excl_tax
  if(filter==='missing')return !state.incl_tax&&!state.excl_tax
  return state[filter]===true
}
