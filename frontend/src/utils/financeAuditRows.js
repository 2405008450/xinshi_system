import {financeNoteValue} from './financeNotePreferences.js'
import {matchesSearchFields} from './searchMatching.js'
import {quotationLineCents,quotationMoney} from './quotation.js'
import {ledgerPaymentState,matchesLedgerPaymentStatus} from './ledgerPaymentStatus.js'
import {settlementModeLabels} from './settlementModes.js'
import {paymentStatusLabels,fullDepositRefundOption,possibleDepositRefund} from './paymentConfirmation.js'

export const financeAuditColumns = [
  {key:'manager',label:'客户经理',width:130},{key:'customer',label:'客户简称',width:170},{key:'subClient',label:'子客户',width:170},
  {key:'pricing',label:'计价/结算',width:200},{key:'settlement',label:'对账单/合并/项目',width:310},
  {key:'amount',label:'总价/应收金额',width:220},{key:'paymentStatus',label:'付款状态',width:150},
  {key:'received',label:'实收金额',width:180},{key:'difference',label:'付款差额（实收－应收）',width:190},
  {key:'rebate',label:'返点',width:120},
  {key:'notes',label:'说明',width:260},{key:'invoice',label:'发票情况',width:150},
  {key:'period',label:'账单月份／账期',width:210},{key:'filled',label:'填写情况',width:170},
  {key:'profit',label:'毛利率',width:100},
]
export const financeAuditDefaultKeys=financeAuditColumns.filter(column=>!['period','filled','invoice','profit'].includes(column.key)).map(column=>column.key)
const get=(row,camel,snake=camel.replace(/[A-Z]/g,letter=>'_'+letter.toLowerCase()))=>row?.[camel]??row?.[snake]
export function sumAuditMoney(values){
  const result={}
  for(const value of values)for(const [currency,amount] of Object.entries(value||{})){
    const cents=quotationLineCents({quantity:1,unit_price:amount},6)
    if(cents!=null)result[currency]=(result[currency]||0n)+cents
  }
  return Object.fromEntries(Object.entries(result).map(([currency,value])=>[currency,quotationMoney(value)]))
}
// 查账与追账共用同一份分币种小计。展示位数只应用于汇总结果，不能先舍入每条流水。
export function auditMoneyRows(rows){
  return [
    {label:'应收金额',kind:'subtotal',amounts:sumAuditMoney(rows.map(row=>row.amounts))},
    {label:'实收金额',kind:'subtotal',amounts:sumAuditMoney(rows.map(row=>row.received))},
    {label:'付款差额',kind:'subtotal',gap:true,amounts:sumAuditMoney(rows.map(row=>row.difference))},
  ]
}
export function auditOutstanding(row){
  const balances={}
  for(const [currency,amount] of Object.entries(row.amounts||{})){
    const due=quotationLineCents({quantity:1,unit_price:amount},6)
    const received=quotationLineCents({quantity:1,unit_price:row.received?.[currency]??0},6)
    if(due!=null&&received!=null)balances[currency]=quotationMoney(due>received?due-received:0n)
  }
  return balances
}
function project(row){
  return {id:String(row.id),rootId:String(get(row,'rootId')||row.id),orderNo:get(row,'orderNo')||'',
    projectName:get(row,'projectName')||'-',clientId:get(row,'clientId'),clientShortName:get(row,'clientShortName')||'—',
    subClientId:get(row,'subClientId'),subClientName:get(row,'subClientShortName')||get(row,'subClientName')||'子客户',
    subClientShortName:get(row,'subClientShortName')||get(row,'subClientName'),settlementParty:get(row,'settlementParty'),
    clientPrimaryManagerNames:get(row,'clientPrimaryManagerNames')||[],
    clientManager:get(row,'clientManager')||get(row,'clientManagerName')||'',
    paymentMethod:get(row,'paymentMethod')||get(row,'settlementMode')||'individual',pricingMode:get(row,'pricingMode')||'metric',
    firstBillingPeriod:get(row,'firstBillingPeriod')||{month:get(row,'billingMonth')},secondBillingPeriod:get(row,'secondBillingPeriod'),
    billingMonth:get(row,'billingMonth'),statementRequired:get(row,'statementRequired'),
    statementStatus:get(row,'statementStatus')||[],billingTotals:get(row,'billingTotals')||{},pageSplit:get(row,'pageSplit'),
    wordCountFilled:get(row,'wordCountFilled')!==false,unitPriceFilled:get(row,'unitPriceFilled')!==false,
  }
}
export function buildFinanceAuditRows(units,{months=[],keyword='',statuses=[],mode='',issue='',combineUnbilled=true,module=''}={}){
  const customers=new Map()
  for(const unit of units){
    const kind=get(unit,'ledgerKind')||'project'
    let projects=(get(unit,'auditProjects')||get(unit,'ledgerProjects')||[unit]).map(project)
    if(months.length)projects=projects.filter(row=>months.includes(row.secondBillingPeriod?.month||row.firstBillingPeriod?.month))
    if(!projects.length)continue
    const unitMonths=get(unit,'ledgerMonths')||get(unit,'months')||[]
    const method=projects[0].paymentMethod
    const cycle=get(unit,'dispatchCycle')
    if(mode&&(cycle?mode!=='dispatch-'+cycle.months:!projects.some(row=>row.paymentMethod===mode)))continue
    if(!matchesSearchFields([get(unit,'ledgerLabel'),...projects.flatMap(row=>[row.projectName,row.orderNo,row.clientShortName,row.subClientName])],keyword))continue
    const statusRow={...unit,payment_status:get(unit,'paymentStatus'),paid_full:get(unit,'paidFull'),received_totals:get(unit,'ledgerReceivedTotals')||get(unit,'receivedTotals'),payment_difference:get(unit,'ledgerPaymentDifference')||get(unit,'paymentDifference')}
    if(!matchesLedgerPaymentStatus(statusRow,statuses))continue
    if(issue==='unpaid'&&ledgerPaymentState(statusRow)==='full')continue
    if(issue==='quantity'&&projects.every(row=>row.wordCountFilled))continue
    if(issue==='price'&&projects.every(row=>row.unitPriceFilled))continue
    if(issue==='fixed'&&!projects.some(row=>row.pricingMode==='fixed'))continue
    if(issue==='workload'&&projects.every(row=>row.pricingMode==='fixed'))continue
    const customerId=get(unit,'clientId')||projects[0].clientId||'unlinked:'+unit.id
    if(!customers.has(customerId))customers.set(customerId,{id:customerId,name:projects[0].clientShortName,entries:[]})
    const customer=customers.get(customerId)
    const subClients=[...new Map(projects.filter(row=>row.subClientId).map(row=>[row.subClientId,{id:row.subClientId,name:row.subClientName}])).values()]
    const subKey=subClients.map(row=>row.id).sort().join('|')||(projects.some(row=>!row.subClientId)?'direct':'')
    const needsStatement=kind!=='statement'&&(get(unit,'auditRequiresStatement')||projects.some(row=>row.statementRequired||row.paymentMethod==='special'))
    const type=kind==='statement'?'statement':needsStatement?'unbilled':['monthly','statement','sub_client'].includes(method)?'merged':'project'
    const entry={module:module||get(unit,'module')||'',id:String(unit.id),customerId,customerName:customer.name,subClients,subKey,type,projects,unit,units:[unit],statusRow,
      methods:[...new Set(projects.map(row=>row.paymentMethod))],pricingModes:[...new Set(projects.map(row=>row.pricingMode))],
      label:get(unit,'ledgerLabel')||get(unit,'name')||projects[0].projectName,
      amounts:get(unit,'ledgerAmounts')||get(unit,'billingTotals')||{},
      excl:get(unit,'totalsExclTax')||{},incl:get(unit,'totalsInclTax')||{},
      received:get(unit,'ledgerReceivedTotals')||get(unit,'receivedTotals')||{},
      difference:get(unit,'ledgerPaymentDifference')||get(unit,'paymentDifference')||{},
      boardId:get(unit,'ledgerBoardId')||unit.id,months:unitMonths,
    }
    // 未入有效单的项目同客户、同子客户归为一组，默认只展开前两项。
    const existing=combineUnbilled&&type==='unbilled'&&customer.entries.find(item=>item.type===type&&item.subKey===subKey)
    if(existing){
      existing.units.push(unit)
      existing.projects.push(...projects)
      for(const field of ['amounts','excl','incl','received','difference'])existing[field]=sumAuditMoney([existing[field],entry[field]])
      existing.methods=[...new Set([...existing.methods,...entry.methods])];existing.pricingModes=[...new Set([...existing.pricingModes,...entry.pricingModes])]
    }else customer.entries.push(entry)
  }
  const result=[]
  for(const customer of customers.values()){
    customer.entries.sort((a,b)=>a.subKey.localeCompare(b.subKey)||['statement','unbilled','merged','project'].indexOf(a.type)-['statement','unbilled','merged','project'].indexOf(b.type))
    let start=0
    for(let i=0;i<customer.entries.length;i++){
      const entry=customer.entries[i]
      if(entry.units.length>1){
        const states=entry.units.map(unit=>{const label=get(unit,'ledgerPaymentLabel');return label==='已付全款'?'full':label==='未付款'?'unpaid':ledgerPaymentState({...unit,payment_status:get(unit,'paymentStatus'),paid_full:get(unit,'paidFull'),received_totals:get(unit,'ledgerReceivedTotals')||get(unit,'receivedTotals')})})
        const full=states.every(state=>state==='full'),unpaid=states.every(state=>state==='unpaid')
        entry.statusLabel=full?'已付全款':unpaid?'未付款':'部分已付款'
        entry.statusRow={payment_status:full?'full':unpaid?'unpaid':states.includes('mid')?'mid':'deposit',received_totals:entry.received,payment_difference:entry.difference}
      }
      entry.customerSpan=i===0?customer.entries.length:0;entry.customerStart=i===0
      if(i===0||entry.subKey!==customer.entries[i-1].subKey){start=i;entry.subClientSpan=1}else{customer.entries[start].subClientSpan++;entry.subClientSpan=0}
      result.push(entry)
    }
  }
  return result
}

export function auditNoteRows(row){return [...new Map((row.units||[row.unit]).flatMap(unit=>get(unit,'ledgerNotes')||unit.items||[unit]).map((item,index)=>[item.id||get(item,'orderNo')||index,item])).values()]}

// 按当前页重新计算，避免分页从客户分组中间开始时简称消失或跨页合并。
export function auditCustomerSpans(rows){
  const spans=rows.map(()=>1)
  let start=0
  rows.forEach((row,index)=>{
    if(index&&row.customerId&&row.customerId===rows[index-1].customerId){spans[start]++;spans[index]=0}
    else start=index
  })
  return spans
}

// 筛选、排序和分页后仅合并当前页连续的同客户、同子客户组合。
export function auditSubClientSpans(rows){
  const spans=rows.map(()=>1)
  let start=0
  rows.forEach((row,index)=>{
    const previous=rows[index-1]
    if(previous&&row.customerId&&row.customerId===previous.customerId&&row.subKey===previous.subKey){spans[start]++;spans[index]=0}
    else start=index
  })
  return spans
}

export function auditPaymentStatus(row){
  if(row.units?.some(possibleDepositRefund)||possibleDepositRefund(row.statusRow)){
    return row.statusLabel==='部分已付款'?'部分已付款（可能需退定金）':fullDepositRefundOption.label
  }
  return row.statusLabel||get(row.unit,'ledgerPaymentLabel')||paymentStatusLabels[ledgerPaymentState(row.statusRow)]||''
}

function matchesAuditPayment(row,selected){
  if(selected.includes(fullDepositRefundOption.value)&&row.units?.some(possibleDepositRefund))return true
  return matchesLedgerPaymentStatus(row.statusRow,selected)
}

export function auditFieldValue(row,key){
  const money=value=>Object.entries(value||{}).map(([currency,amount])=>`${currency} ${amount}`).join(' / ')
  const pricing={fixed:'固定收费',metric:row.module==='recruitment'?'按人数':'按工作量',workload:row.module==='recruitment'?'按人数':'按工作量',aggregate:'子订单汇总'}
  if(key==='followupCount')return row.followupKnown?row.followup?.count||0:''
  if(key==='followupPeople')return (row.followup?.people||[]).map(person=>`${person.person_name} ${person.count} 次`).join('、')
  return {customer:row.customerName,subClient:row.subClients.map(item=>item.name).join('、'),
    pricing:row.pricingModes.map(mode=>pricing[mode]||mode).join('／')+' · '+row.methods.map(mode=>settlementModeLabels[mode]||mode).join('／'),
    settlement:[row.label,...row.projects.map(project=>project.projectName)].join(' '),
    amount:[row.amounts,row.excl,row.incl].map(money).join(' '),received:money(row.received),difference:money(row.difference),
    paymentStatus:auditPaymentStatus(row),
    manager:[...new Set(row.projects.flatMap(project=>project.clientPrimaryManagerNames||[]))].filter(Boolean).join('、'),
    period:row.projects.map(project=>{const period=project.secondBillingPeriod||project.firstBillingPeriod;return period?.month?`${period.month} ${period.number?'第'+period.number+'期':'未分账期'}`:''}).join('、'),
    filled:`${row.module==='recruitment'?'人数':'工作量'}：${row.projects.every(project=>project.wordCountFilled)?'已填':'未填'} 单价：${row.projects.every(project=>project.unitPriceFilled)?'已填':'未填'}`,
    notes:auditNoteRows(row).map(item=>financeNoteValue(item,'internal')+' '+financeNoteValue(item,'customer')).join(' '),
    rebate:get(row.unit,'ledgerRebate')?.rate||'',invoice:get(row.unit,'invoiceStatus')||'',profit:'待开发',
  }[key]??''
}

export function arrangeFinanceAuditRows(rows,filters={},sort={}){
  const values=rows.filter(row=>Object.entries(filters).every(([key,value])=>{
    if(key==='paymentStatus'&&Array.isArray(value))return matchesAuditPayment(row,value)
    return value?.op==='is_empty'?!String(auditFieldValue(row,key)).trim():matchesSearchFields([auditFieldValue(row,key)],String(value??''))
  }))
  const comparator=(a,b)=>String(auditFieldValue(a,sort.prop)).localeCompare(String(auditFieldValue(b,sort.prop)),'zh-CN',{numeric:true})*(sort.order==='descending'?-1:1)
  const customers=new Map()
  for(const row of values){if(!customers.has(row.customerId))customers.set(row.customerId,new Map());const children=customers.get(row.customerId);if(!children.has(row.subKey))children.set(row.subKey,[]);children.get(row.subKey).push({...row})}
  let groups=[...customers.values()].map(children=>[...children.values()])
  if(sort.prop&&sort.order){for(const children of groups){for(const entries of children)entries.sort(comparator);children.sort((a,b)=>comparator(a[0],b[0]))}groups.sort((a,b)=>comparator(a[0][0],b[0][0]))}
  return groups.flatMap(children=>{const entries=children.flat();for(const [i,row] of entries.entries()){row.customerStart=i===0;row.customerSpan=i===0?entries.length:0}for(const group of children)for(const [i,row] of group.entries())row.subClientSpan=i===0?group.length:0;return entries})
}


export function financeAuditCounts(rows){
  const groups=Object.fromEntries(['total','paid','partial','fullDifference','unpaid'].map(key=>[key,{clients:new Set(),projects:new Set(),units:new Set()}]))
  const seen=new Set()
  for(const row of rows)for(const unit of row.units||[row.unit]){
    if(seen.has(unit.id))continue
    seen.add(unit.id)
    const label=get(unit,'ledgerPaymentLabel'),state=ledgerPaymentState({...unit,payment_status:get(unit,'paymentStatus'),paid_full:get(unit,'paidFull'),received_totals:get(unit,'ledgerReceivedTotals')||get(unit,'receivedTotals')})
    const full=label?label==='已付全款':state==='full',paid=label?label!=='未付款':state!=='unpaid'
    const keys=['total',paid?'paid':'unpaid']
    if(paid&&!full)keys.push('partial')
    if(full&&Object.values(get(unit,'ledgerPaymentDifference')||get(unit,'paymentDifference')||{}).some(value=>Number(value)!==0))keys.push('fullDifference')
    for(const key of keys){
      const group=groups[key],client=get(unit,'clientId')||row.customerId
      if(client)group.clients.add(client)
      for(const id of get(unit,'ledgerRootIds')||(get(unit,'auditProjects')||row.projects).map(item=>item.id))group.projects.add(id)
      group.units.add(unit.id)
    }
  }
  return Object.fromEntries(Object.entries(groups).map(([key,value])=>[key,{clientCount:value.clients.size,projectCount:value.projects.size,unitCount:value.units.size}]))
}


export function arrangeCollectionRows(rows,filters={},sort={}){
  const {paymentStatus,...otherFilters}=filters
  const selected=Array.isArray(paymentStatus)?paymentStatus:[]
  const candidates=rows.filter(row=>paymentStatus?.op==='is_empty'?false:selected.length?matchesAuditPayment(row,selected):ledgerPaymentState(row.statusRow)!=='full'||Object.values(row.difference||{}).some(amount=>Number(amount)<0))
  return arrangeFinanceAuditRows(candidates,otherFilters,sort)
}
