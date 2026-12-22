import {matchesSearchFields} from './searchMatching.js'

export function matchesComparison(item,orders,keyword){
  if(!keyword)return true
  const fields=[item.clientName,item.projectName,item.label,...(item.names||[])]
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

function distance(value){
  return value??Number.MAX_SAFE_INTEGER
}

function byRule(a,b){
  return Number(b.method_same)-Number(a.method_same)
    || (a.rule||'Z').localeCompare(b.rule||'Z')
    || distance(a.distance)-distance(b.distance)
    || distance(a.created_gap)-distance(b.created_gap)
}

export function rankedComparisonGroups(data){
  const ranked=data.ranked
  return {
    combined_date:ranked.filter(i=>i.names.length&&i.rule).sort(byRule),
    combined:ranked.filter(i=>i.names.length&&!i.rule).sort((a,b)=>
      Number(b.method_same)-Number(a.method_same)||distance(a.created_gap)-distance(b.created_gap)),
    eligible:ranked.filter(i=>!i.names.length&&i.rule).sort(byRule),
    exact:ranked.filter(i=>i.names.length||!i.rule).sort((a,b)=>Number(b.net_exact)-Number(a.net_exact)||byRule(a,b)),
    near:[...data.near].sort((a,b)=>Number(a.gap)-Number(b.gap)),
    projects:data.projects
  }
}
