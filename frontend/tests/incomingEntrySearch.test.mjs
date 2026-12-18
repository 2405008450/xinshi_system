import assert from 'node:assert/strict'
import test from 'node:test'
import { matchesIncomingEntry } from '../src/utils/incomingEntrySearch.js'

const bank = Object.freeze({account:'gz_gf', accountName:'（广州总公司）广发网银', currency:'CNY', line:2})
const rows = [
  {...bank,payer:'广发银行股份有限公司成都分行',amount:'358.00'},
  {...bank,payer:'广 州示例企业',amount:'1300.00',transaction_remark:'项目尾款'},
  {...bank,payer:'深圳示例企业',amount:'1,300.00',transaction_fields:[{label:'交易附言',value:'广州展会'}]},
]

test('进账汇总按每笔户名和详情搜索，收款银行名称不影响结果',()=>{
  const results = text => rows.filter(row => matchesIncomingEntry(row,text))
  assert.deepEqual(results('广州'),rows.slice(1))
  assert.deepEqual(results('广州 358'),[])
  assert.deepEqual(results('广发'),[rows[0]])
  assert.deepEqual(results('广州 尾款'),[rows[1]])
  assert.deepEqual(results('展会 交易附言'),[rows[2]])
  assert.deepEqual(results('网银'),[])
  assert.deepEqual(results(''),rows)
})

test('全半角、金额千分位及多个关键词跨流水字段匹配，保留字面符号',()=>{
  for (const term of ['1,300.00 cny 广州','广州　１，３００','1300.00 广州']) {
    assert.deepEqual(rows.filter(row => matchesIncomingEntry(row,term)),rows.slice(1))
  }
  const entry = {...bank,payer:'West Bay',counterparty:'124 523',reviewer:'演示人员',
    target:{projectName:'项目(A)',orderNo:'TB-001',period:'2026-11',clientName:'Example_Group'}}
  assert.ok(matchesIncomingEntry(entry,'2026-11 westbay 演示 TB-001 124523 (A) example_group'))
  assert.equal(matchesIncomingEntry(entry,'West %'),false)
  assert.equal(matchesIncomingEntry(entry,'ExampleXGroup'),false)
})

test('可检索复读候选、历史原行、取消匹配的订单和关联的原币实收金额',()=>{
  const entry = {...bank,payer:'东省企业协会',payer_candidates:['广东省企业协会'],original_cells:['演示付款备注'],
    removed_target:{label:'项目 TP-001'},registered_link:{amount:'2345.00',currency:'USD'}}
  assert.ok(matchesIncomingEntry(entry,'广东省 TP-001 备注 usd 2,345'))
})
