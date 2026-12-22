import test from 'node:test'
import assert from 'node:assert/strict'
import {reviewStateKeys,childKey,registrationState} from '../src/utils/incomingReviewKinds.js'

test('一级和二级可跨组多选，重叠流水只出现一次',()=>{
  const rows=[
    reviewStateKeys({registered_link:{},target:{}},'系统已成功核对'),
    reviewStateKeys({reason:'整百金额须人工核实'},'需人工核对','收入或金额存疑'),
    reviewStateKeys({},'需人工核对','仅金额匹配'),
    reviewStateKeys({},'未匹配客户')
  ]
  const selected=['系统已成功核对',registrationState,childKey('需人工核对','整百金额'),childKey('需人工核对','仅金额匹配')]
  assert.equal(rows.filter(keys=>selected.some(s=>keys.has(s))).length,3)
})
test('人工直接关联与系统核对后再人工确认可以区分',()=>{
  const row={target:{},registered_link:{},reviewer:'经理'}
  const state='人工已核对'
  assert.equal(reviewStateKeys(row,state).has(registrationState),false)
  row.history=[{registration_checked:true}]
  assert.ok(reviewStateKeys(row,state).has(childKey(registrationState,state)))
  assert.ok(reviewStateKeys({registration_checked:true},'需人工核对').has(childKey('需人工核对','已有付款登记待核实')))
})

test('LULU微信近似匹配同时属于人工登记复核，原因只计入近似匹配',()=>{
  const keys=reviewStateKeys({registration_checked:true},'需人工核对','近似匹配')
  assert.ok(keys.has(childKey('需人工核对','近似匹配')))
  assert.ok(keys.has(childKey(registrationState,'需人工核对')))
  assert.ok(!keys.has(childKey('需人工核对','已有付款登记待核实')))
})
