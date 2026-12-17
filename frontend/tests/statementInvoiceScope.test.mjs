import test from 'node:test'
import assert from 'node:assert/strict'
import { matchesStatementInvoiceUnit as matches } from '../src/utils/statementInvoiceScope.js'

const scope = {clientId:'a', months:['2026-12'], periodNumber:2}
const unit = {client_id:'a', billing_month:'2026-12', settlement_period_number:2}
test('只显示当前客户、月份与期次的全部结算单元', () => {
  for (const ledger_kind of ['project','merged','statement']) assert.ok(matches({...unit,ledger_kind},scope))
  assert.ok(!matches({...unit,client_id:'b'},scope))
  assert.ok(!matches({...unit,ledger_months:['2026-11']},scope))
  assert.ok(!matches({...unit,settlement_period_number:null},scope))
  assert.ok(matches({...unit,settlement_period_number:null},{...scope,periodNumber:null}))
})
test('跨月对账单按本单期次筛选，忽略同一项目关联的其他单据', () => {
  const board = {...unit,ledger_months:['2026-11','2026-12'],ledger_board_id:'x',
    audit_projects:[{statement_status:[{board_id:'y',period_number:2},{board_id:'x',period_number:1}]}]}
  assert.ok(!matches(board,scope))
  assert.ok(matches(board,{...scope,periodNumber:1}))
})
