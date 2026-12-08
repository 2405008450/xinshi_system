import test from 'node:test'
import assert from 'node:assert/strict'
import {arrangeFinanceProcessRows,financeProcessFieldValue} from '../src/utils/financeProcessTable.js'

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
