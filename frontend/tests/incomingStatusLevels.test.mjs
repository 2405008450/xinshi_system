import test from 'node:test'
import assert from 'node:assert/strict'
import {reviewDisplayStatus,reviewActions,manualStates,reviewStateKeys,childKey,registrationState} from '../src/utils/incomingReviewKinds.js'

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


test('已关联、已推荐和仅有候选互斥，按实际操作分别计数',()=>{
  const rows=[
    [{target:{},registered_link:{}},'已系统自动匹配但存疑','系统已关联，待人工确认','确认已有付款关联'],
    [{target:{},reason:'同金额有多个结算单元'},'需人工核对','系统已推荐，待人工确认','确认推荐的结算单元'],
    [{options:[{key:'first'}],registration_checked:true},'需人工核对','需人工选择匹配','从候选中选择']
  ]
  for(const [row,raw,label,action] of rows){
    const status=reviewDisplayStatus(row,raw)
    assert.equal(status,label)
    assert.equal(reviewActions[status],action)
    const keys=reviewStateKeys(row,status,'同金额多个结算单元')
    assert.deepEqual(manualStates.filter(key=>keys.has(key)),[label])
    if(row.registered_link||row.registration_checked)assert.ok(keys.has(childKey(registrationState,status)))
    else assert.ok(keys.has(childKey(status,'同金额多个结算单元')))
  }
})

test('识别异常、客户无项目及最终核对状态有独立提示',()=>{
  assert.equal(reviewDisplayStatus({review_kind:'户名识别不一致'},'需人工核对'),'识别异常，待核实')
  assert.equal(reviewDisplayStatus({no_projects:true},'需人工核对'),'客户无项目')
  assert.equal(reviewActions['客户无项目'],'核实项目的客户归属')
  for(const label of ['已覆盖','人工已核对','系统已成功核对','系统已成功核对（可能需退定金）']){
    assert.equal(reviewDisplayStatus({target:{},registered_link:{}},label),label)
  }
})
