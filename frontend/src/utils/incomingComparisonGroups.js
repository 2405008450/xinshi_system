import {matchesSearchFields} from './searchMatching.js'
import {accountsWithoutPayerName} from './incomingAccounts.js'

export function matchesComparison(item,orders,keyword){
  if(!keyword)return true
  const fields=[item.clientName,item.candidate_name,item.projectName,item.label,...(item.names||[])]
  const addDate=value=>{
    if(!value)return
    const date=String(value).slice(0,10)
    fields.push(date,date.replaceAll('-','/'),date.replaceAll('-',''),date.replace('-','年').replace('-','月')+'日')
  }
  addDate(item.date)
  for(const number of new Set([item.orderNo,...(item.orders||[])])){
    if(!number)continue
    const order=orders?.[item.module]?.[item.client]?.[number]
    fields.push(number,order?.name)
    addDate(order?.date)
  }
  return matchesSearchFields(fields,keyword)
}

export const rankedComparisonTabs=['combined_date','combined','eligible','exact','near','projects']
export const comparisonTitles={combined_date:'客户名＋同额＋日期',combined:'客户名＋同额',
  eligible:'同额＋日期',exact:'同额',near:'近似金额',projects:'客户名候选项目'}
export const disabledComparisonTab=(account,key)=>accountsWithoutPayerName.includes(account)
  && ['combined_date','combined','projects'].includes(key)

export function firstComparisonTab(data,account){
  if(!Array.isArray(data.ranked))return 'combined_date'
  const groups=comparisonGroups(data)
  return ['combined_date','combined','eligible','exact','projects','near'].find(
    key=>!disabledComparisonTab(account,key)&&groups[key].length
  )||'eligible'
}

export function comparisonTabCounts(report,data){
  if(Array.isArray(data?.ranked)){
    const groups=comparisonGroups(data)
    return Object.fromEntries(rankedComparisonTabs.map(key=>[key,groups[key].length]))
  }
  const counts=report.rank_counts
  // 历史快照中的 exact 是同额并集，第四个页签已排除第三个页签。
  const exact=Number.isInteger(counts?.exact)&&Number.isInteger(counts.eligible)&&counts.exact>=counts.eligible
    ?counts.exact-counts.eligible:undefined
  return {...counts,exact,
    near:report.near,projects:report.project_count}
}

function distance(value){
  return value??Number.MAX_SAFE_INTEGER
}

function byRule(a,b){
  return Number(b.method_same)-Number(a.method_same)
    || (a.rule||'Z').localeCompare(b.rule||'Z')
    || distance(a.distance)-distance(b.distance)
    || distance(a.created_gap)-distance(b.created_gap)
}

function comparisonGroups(data){
  const ranked=data.ranked
  return {
    combined_date:ranked.filter(i=>i.names?.length&&i.rule),
    combined:ranked.filter(i=>i.names?.length&&!i.rule),
    eligible:ranked.filter(i=>!i.names?.length&&i.rule),
    exact:ranked.filter(i=>i.names?.length||!i.rule),
    near:data.near||[],
    projects:data.projects||[]
  }
}

export function rankedComparisonGroups(data){
  const groups=comparisonGroups(data)
  groups.combined_date.sort(byRule)
  groups.combined.sort((a,b)=>Number(b.method_same)-Number(a.method_same)||distance(a.created_gap)-distance(b.created_gap))
  groups.eligible.sort(byRule)
  groups.exact.sort((a,b)=>Number(b.net_exact)-Number(a.net_exact)||byRule(a,b))
  groups.near=[...groups.near].sort((a,b)=>Number(a.gap)-Number(b.gap))
  return groups
}

// 仅登记候选由第一笔付款复制而来，多笔时不能用其 ID 替用户做选择。
export function comparisonMatchTarget(item){
  const payment=!!(item.registration_only || item.date_status || item.payment_id)
  const paymentId=item.registration_only && item.registrations?.length
    ? (item.registrations.length===1 ? item.registrations[0].payment_id : '')
    : item.payment_id
  return {payment,paymentId:paymentId||''}
}
