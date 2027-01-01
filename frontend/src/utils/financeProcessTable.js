import {matchesSearchFields} from './searchMatching.js'

export const financeProcessColumns=[
  {key:'order_no',label:'订单号',width:165},{key:'project_name',label:'项目名称',width:220},
  {key:'client_name',label:'客户简称',width:180},{key:'manager_name',label:'客户经理',width:140},
  {key:'workload',label:'工作量填写',width:145},{key:'price',label:'单价填写',width:145},
  {key:'direction',label:'翻译方向填写',width:155},{key:'quotation',label:'报价单需求填写',width:165},
  {key:'statementRequirement',label:'对账单需求填写',width:165},{key:'tax',label:'发票（是否含税）填写',width:180},
  {key:'boards',label:'有效对账单',width:220},
  {key:'has_payment_proof',label:'有无付款水单',width:185},
  {key:'has_incoming',label:'有无进账流水',width:160},
]
export function processPaymentStatus(row,key){
  const value=key==='has_payment_proof'?(row.has_payment_proof??row.hasPaymentProof):(row.has_incoming??row.hasIncoming)
  return value===true?'有':value===false?'无':'待核实'
}
export function transferProofStatus(row){
  const enabled=row.transfer_enabled??row.transferEnabled
  if(!enabled)return ''
  const has=row.has_transfer_proof??row.hasTransferProof
  const missing=row.missing_transfer_proof??row.missingTransferProof
  return has?(missing?'部分缺失':'有'):'无'
}
export function financeBoardLabel(board,index){
  return String(board.number||board.boardName||board.name||'有效对账单 '+(index+1))
}
function boardValues(row){
  if(!row.statement_required)return ['无需对账单']
  if(!row.statement_known)return ['待核对']
  return row.boards?.length?row.boards.map(financeBoardLabel):['尚无有效对账单']
}
export function financeProcessFieldValue(row,key){
  if(['order_no','project_name','client_name','manager_name'].includes(key))return String(row[key]??'')
  if(key==='boards')return boardValues(row).join('、')
  if(key==='has_payment_proof'||key==='has_incoming')return processPaymentStatus(row,key)
  const missing=row.missingChildren?.[key]?.length||0
  if(missing)return `${missing} 个子订单未填写`
  const filled=key==='direction'?row.directionFilled:['workload','price'].includes(key)?row.completion?.[key]:row.requirements?.[key]
  if(!filled)return '未填写'
  return key==='quotation'?(row.quotation_required?'需报价单':'无需报价单'):key==='statementRequirement'?(row.statement_requirement?'需对账单':'无需对账单'):key==='tax'?({incl_tax:'含税',excl_tax:'不含税'}[row.tax_mode]||'已填写'):'已填写'
}
function filterValues(row,key){
  if(key==='has_payment_proof'){
    const status=transferProofStatus(row)
    const values=[processPaymentStatus(row,key)]
    if(status){
      values.push('已启用中转后支付','中转截图'+status)
      if(status!=='有')values.push('缺少中转截图（含部分缺失）')
    }else if((row.transfer_enabled??row.transferEnabled)===false)values.push('未启用中转后支付')
    return values
  }
  return key==='boards'?boardValues(row):[financeProcessFieldValue(row,key)]
}
export function financeProcessColumnDefinition(column,rows){
  const {key}=column
  if(['order_no','project_name','client_name'].includes(key))return {...column,type:'text'}
  const values=new Set()
  function visit(items){
    for(const row of items){
      for(const value of filterValues(row,key))if(value.trim())values.add(value)
      if(row.children?.length)visit(row.children)
    }
  }
  visit(rows)
  const labels=key==='has_payment_proof'?{
    有:'有客户截图',无:'无客户截图',待核实:'客户截图待核实',
    中转截图有:'有中转截图（齐全）',中转截图无:'无中转截图',中转截图部分缺失:'部分中转截图缺失'
  }:null
  if(labels&&!(values.has('中转截图部分缺失')&&values.has('中转截图无')))values.delete('缺少中转截图（含部分缺失）')
  const options=[...values].sort(new Intl.Collator('zh-CN',{numeric:true}).compare).map(value=>({
    label:labels?.[value]??value,value
  }))
  return {...column,type:'select',multiple:true,options}
}
export function arrangeFinanceProcessRows(rows,filters={},sort={}){
  const matches=row=>Object.entries(filters).every(([key,value])=>{
    if(key==='has_payment_proof'&&Array.isArray(value)){
      const flags=filterValues(row,key)
      const groups=[['有','无','待核实'],['已启用中转后支付','未启用中转后支付'],
        ['中转截图有','中转截图无','中转截图部分缺失','缺少中转截图（含部分缺失）']]
      return groups.every(group=>!value.some(v=>group.includes(v))||value.some(v=>group.includes(v)&&flags.includes(v)))
    }
    if(Array.isArray(value))return !value.length||filterValues(row,key).some(item=>value.includes(item))
    const text=financeProcessFieldValue(row,key)
    if(value?.op==='is_empty')return !text.trim()
    return matchesSearchFields([text],String(value??''))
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
