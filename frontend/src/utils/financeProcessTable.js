import {matchesSearchFields} from './searchMatching.js'

export const financeProcessColumns=[
  {key:'order_no',label:'订单号',width:165},{key:'project_name',label:'项目名称',width:220},
  {key:'client_name',label:'客户简称',width:180},{key:'manager_name',label:'客户经理',width:140},
  {key:'workload',label:'工作量填写',width:145},{key:'price',label:'单价填写',width:145},
  {key:'direction',label:'翻译方向填写',width:155},{key:'quotation',label:'报价单需求填写',width:165},
  {key:'statementRequirement',label:'对账单需求填写',width:165},{key:'tax',label:'发票（是否含税）填写',width:180},
  {key:'boards',label:'有效对账单',width:220},
]
export function financeProcessFieldValue(row,key){
  if(['order_no','project_name','client_name','manager_name'].includes(key))return String(row[key]??'')
  if(key==='boards')return !row.statement_required?'无需对账单':!row.statement_known?'待核对':!row.boards?.length?'尚无有效对账单':row.boards.map((board,index)=>board.number||board.boardName||board.name||'有效对账单 '+(index+1)).join('、')
  const missing=row.missingChildren?.[key]?.length||0
  if(missing)return `${missing} 个子订单未填写`
  const filled=key==='direction'?row.directionFilled:['workload','price'].includes(key)?row.completion?.[key]:row.requirements?.[key]
  if(!filled)return '未填写'
  return key==='quotation'?(row.quotation_required?'需报价单':'无需报价单'):key==='statementRequirement'?(row.statement_requirement?'需对账单':'无需对账单'):key==='tax'?({incl_tax:'含税',excl_tax:'不含税'}[row.tax_mode]||'已填写'):'已填写'
}
export function arrangeFinanceProcessRows(rows,filters={},sort={}){
  const matches=row=>Object.entries(filters).every(([key,value])=>{
    const text=financeProcessFieldValue(row,key)
    if(value?.op==='is_empty')return !text.trim()
    return Array.isArray(value)?!value.length||value.includes(text):matchesSearchFields([text],String(value??''))
  })
  function visit(items){
    const result=items.flatMap(row=>{
      if(matches(row))return [{...row,children:sortOnly(row.children||[])}]
      const children=visit(row.children||[])
      return children.length?[{...row,children}]:[]
    })
    return sortLevel(result)
  }
  function sortOnly(items){
    return sortLevel(items.map(row=>({...row,children:sortOnly(row.children||[])})))
  }
  function sortLevel(items){
    const result=[...items]
    if(sort.prop&&sort.order)result.sort((a,b)=>financeProcessFieldValue(a,sort.prop).localeCompare(financeProcessFieldValue(b,sort.prop),'zh-CN',{numeric:true})*(sort.order==='descending'?-1:1))
    return result
  }
  return visit(rows)
}
