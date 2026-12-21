import test from 'node:test'
import assert from 'node:assert/strict'
import { compareIncomingAmounts } from '../src/utils/incomingAmountOrder.js'

test('进账700，按总额优先700，按待收优先1000减300', () => {
  const total = { due_gap:'0.00', net_gap:'20.00', gap:'20.00' }
  const balance = { due_gap:'300.00', net_gap:'0.00', gap:'0.00' }
  assert.ok(compareIncomingAmounts(total,balance,'gap') < 0)
  assert.ok(compareIncomingAmounts(total,balance,'net') > 0)
  assert.equal(compareIncomingAmounts(total,balance,'date'),0)
})

test('付款登记按差额排序时缺失应收的候选靠后', () => {
  const unknown = { registration:{}, gap:'0.00' }
  const known = { registration:{}, gap:'1.00', net_gap:'0.01' }
  assert.ok(compareIncomingAmounts(unknown,known,'net') > 0)
  assert.ok(compareIncomingAmounts(unknown,known,'gap') < 0)
  assert.equal(compareIncomingAmounts(unknown,unknown,'net'),0)
})
