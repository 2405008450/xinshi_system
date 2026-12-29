const processGroups=[
  ['填写',['workload','price','direction']],
  ['单据',['quotation','statementRequirement','tax','boards']],
  ['收款',['has_payment_proof','has_incoming']],
]
const auditGroups=[
  ['客户',['manager','subClient']],
  ['结算',['pricing','settlement','period']],
  ['金额',['amount','received','difference','paymentStatus']],
  ['其他',['rebate','notes','invoice','filled','profit']],
]
const collectionGroups=[...auditGroups.slice(0,3),['跟进',['notes','followupCount','followupPeople']]]

export function ledgerGroups(mode,columns){
  const groups=mode==='process'?processGroups:mode==='collection'?collectionGroups:auditGroups
  const visible=new Set(columns.map(c=>c.key))
  return groups.map(([label,keys])=>({label,keys:keys.filter(key=>visible.has(key))})).filter(g=>g.keys.length)
}

export function toggleLedgerColumns(current,keys){
  const next=new Set(current)
  const expand=keys.every(k=>next.has(k))
  for(const key of keys)expand?next.delete(key):next.add(key)
  return next
}

const shortLabels={
  manager:'经理',subClient:'子客',pricing:'计价',settlement:'结算',amount:'应收',received:'实收',difference:'差额',
  paymentStatus:'付款',followupCount:'次数',followupPeople:'跟进',period:'账期',filled:'填写',profit:'毛利',
  order_no:'订单',project_name:'项目',client_name:'客户',manager_name:'经理',workload:'工作',price:'单价',
  direction:'方向',quotation:'报价',statementRequirement:'需求',tax:'含税',boards:'账单',
  has_payment_proof:'水单',has_incoming:'流水',
}
export function ledgerShortLabel(column){
  if(column.label==='人数填写')return '人数'
  return shortLabels[column.key]||column.label.slice(0,2)
}
