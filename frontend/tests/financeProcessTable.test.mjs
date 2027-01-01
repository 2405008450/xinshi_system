import test from 'node:test'
import assert from 'node:assert/strict'
import {arrangeFinanceProcessRows,financeProcessFieldValue,financeProcessColumnDefinition} from '../src/utils/financeProcessTable.js'

test('中转筛选排除普通付款，可交叉筛选客户截图和部分缺图',()=>{
  const rows=[
    {id:'plain',has_payment_proof:true,transfer_enabled:false},
    {id:'missing',has_payment_proof:true,transfer_enabled:true,has_transfer_proof:false,missing_transfer_proof:true},
    {id:'ok',hasPaymentProof:false,transferEnabled:true,hasTransferProof:true},
    {id:'partial',hasPaymentProof:false,transferEnabled:true,hasTransferProof:true,missingTransferProof:true}
  ]
  const ids=(...values)=>arrangeFinanceProcessRows(rows,{has_payment_proof:values}).map(row=>row.id)
  assert.deepEqual(ids('中转截图无'),['missing'])
  assert.deepEqual(ids('中转截图有'),['ok'])
  assert.deepEqual(ids('缺少中转截图（含部分缺失）'),['missing','partial'])
  assert.deepEqual(ids('有','已启用中转后支付'),['missing'])
  assert.deepEqual(ids('无','中转截图有','中转截图部分缺失'),['ok','partial'])
  assert.ok(financeProcessColumnDefinition({key:'has_payment_proof'},rows).options.some(o=>o.label==='无中转截图'))
})

const row=(id,order,filled=true,children=[])=>({id,order_no:order,project_name:id,children,completion:{workload:filled,price:filled},requirements:{quotation:true,tax:true},quotation_required:false,tax_mode:'excl_tax',missingChildren:{},statement_required:true,statement_known:true,boards:[]})
test('流程列按同一项目组合筛选，保留命中子订单的上下文并在分页前自然排序',()=>{
  const input=[row('parent','TP-10',true,[row('target','TP-10.2',false),row('other','TP-10.1')]),row('second','TP-2')]
  const result=arrangeFinanceProcessRows(input,{project_name:'TARGET',workload:['未填写']},{prop:'order_no',order:'descending'})
  assert.equal(result.length,1)
  assert.deepEqual(result[0].children.map(child=>child.id),['target'])
  assert.deepEqual(arrangeFinanceProcessRows(input,{}, {prop:'order_no',order:'ascending'}).map(item=>item.id),['second','parent'])
  assert.equal(input[0].children[0].id,'target')
  assert.equal(input[0].children.length,2)
})
test('流程状态筛选沿用表格展示语义，区分无需、缺失、待核对和已有对账单',()=>{
  const value=row('a','TP-1')
  assert.equal(financeProcessFieldValue(value,'quotation'),'无需报价单')
  assert.equal(financeProcessFieldValue(value,'tax'),'不含税')
  assert.equal(financeProcessFieldValue(value,'boards'),'尚无有效对账单')
  assert.equal(financeProcessFieldValue({...value,statement_known:false},'boards'),'待核对')
  assert.equal(financeProcessFieldValue({...value,statement_required:false},'boards'),'无需对账单')
  assert.equal(financeProcessFieldValue({...value,boards:[{number:'TB-1'}]},'boards'),'TB-1')
  assert.equal(financeProcessFieldValue({...value,missingChildren:{price:[{},{}]}},'price'),'2 个子订单未填写')
  assert.equal(arrangeFinanceProcessRows([value],{project_name:{op:'is_empty'}}).length,0)
})
test('客户经理和有效对账单按全部查询结果去重，支持折叠子订单及多张单据',()=>{
  const child={...row('child','TP-21.1'),manager_name:'李四',boards:[{number:'TB-2'},{boardName:'甲、乙'}]}
  const rows=Array.from({length:21},(_,i)=>({...row(String(i),'TP-'+(i+1)),manager_name:'张三'}))
  rows[20].children=[child]
  rows[0].statement_required=false
  rows[1].statement_known=false
  for(const [key,expected] of [
    ['manager_name',['张三','李四']],
    ['boards',['无需对账单','待核对','尚无有效对账单','TB-2','甲、乙']]
  ]){
    const def=financeProcessColumnDefinition({key},rows)
    assert.equal(def.type,'select')
    assert.equal(def.multiple,true)
    assert.deepEqual(def.options.map(o=>o.value).sort(),expected.sort())
  }
  for(const board of ['TB-2','甲、乙']){
    const result=arrangeFinanceProcessRows(rows,{manager_name:['李四'],boards:[board]})
    assert.deepEqual(result.map(item=>item.id),['20'])
    assert.equal(result[0].children[0].id,'child')
  }
  assert.equal(arrangeFinanceProcessRows(rows,{boards:['无需对账单','待核对']}).length,2)
  assert.equal(arrangeFinanceProcessRows(rows,{boards:[],manager_name:[]}).length,21)
})
test('付款水单与进账流水独立多选，兼容笔译与其他模块，旧接口缺字段不显示无',()=>{
  const rows=[
    {id:'a',hasPaymentProof:true,hasIncoming:false},
    {id:'b',has_payment_proof:false,has_incoming:true},
    {id:'old'}
  ]
  for(const key of ['has_payment_proof','has_incoming']){
    const def=financeProcessColumnDefinition({key},rows)
    assert.equal(def.multiple,true)
    assert.deepEqual(new Set(def.options.map(item=>item.value)),new Set(['有','无','待核实']))
  }
  assert.deepEqual(arrangeFinanceProcessRows(rows,{has_payment_proof:['有'],has_incoming:['无']}).map(r=>r.id),['a'])
  assert.deepEqual(arrangeFinanceProcessRows(rows,{has_incoming:['有']}).map(r=>r.id),['b'])
})
