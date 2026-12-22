import test from 'node:test'
import assert from 'node:assert/strict'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {paymentConfirmationForm,paymentConfirmationPayload,clearPaymentSelection} from '../src/utils/paymentConfirmation.js'

test('四类项目往返保存计划时保持未付款，清除实收不清计划，清除计划不修改实收',()=>{
  const plan={mode:'installments',total:'80.00',currency:'CNY',items:[
    {stage:'deposit',amount:'10.00',timing:{date:'2026-12-20'}},{stage:'mid',amount:'20.00',timing:{start:'2026-12-21',end:'2026-12-23'}},{stage:'final',amount:'50.00',timing:'pending'},
  ]}
  for(const value of [{paymentPlan:plan,paymentPlanVersion:'v1'},{payment_plan:plan,payment_plan_version:'v1'}]){
    const form=businessPaymentForm({confirmation:value})
    const {confirmation,payments}=businessPaymentPayload(form)
    assert.deepEqual(confirmation.payment_plan,plan)
    assert.equal(confirmation.payment_plan_version,'v1')
    assert.equal(confirmation.is_paid,false)
    assert.deepEqual(payments,[])
    assert.deepEqual(paymentConfirmationPayload(clearPaymentSelection(form.paymentConfirmation)).payment_plan,plan)
    form.paymentConfirmation.paymentPlan.items[0].amount=123
    assert.equal(plan.items[0].amount,'10.00')
  }
  assert.ok(!('payment_plan' in paymentConfirmationPayload(paymentConfirmationForm())))
  const paid=paymentConfirmationForm({is_paid:true,payment_option:'full',full_payment_amount:'80.00',payment_plan:plan})
  paid.paymentPlan=null
  const result=paymentConfirmationPayload(paid)
  assert.equal(result.payment_plan,null)
  assert.equal(result.full_payment_amount,80)
  assert.equal(result.is_paid,true)
})

test('标注复用付款表单保留币种、每期凭证、计划金额和香港时间',()=>{
  const value={confirmation:{is_paid:true,payment_option:'deposit'},payments:[{stage_type:'deposit',currency:'USD',planned_amount:'100',actual_amount:'80',proofs:'凭证',payment_time:'2026-11-24T15:00:00+08:00'}]}
  const payload=businessPaymentPayload(businessPaymentForm(value))
  assert.equal(payload.payments[0].currency,'USD')
  assert.equal(payload.payments[0].planned_amount,100)
  assert.equal(payload.payments[0].actual_amount,80)
  assert.equal(payload.payments[0].proofs,'凭证')
  assert.equal(payload.payments[0].payment_time,'2026-11-24T15:00:00+08:00')
})
test('历史全款日期在表单回填后保留',()=>{
  assert.equal(businessPaymentPayload(businessPaymentForm({full_payment_received_on:'2026-11-20'})).full_payment_received_on,'2026-11-20')
})
