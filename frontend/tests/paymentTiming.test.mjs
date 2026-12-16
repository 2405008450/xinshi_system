import test from 'node:test'
import assert from 'node:assert/strict'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {paymentDetailsForm,paymentDetailsPayload} from '../src/utils/paymentDetails.js'
import {paymentTimingLabel} from '../src/utils/paymentTiming.js'

test('分次付款保留香港时间和历史时刻，区间不冒充单日',()=>{
  const [legacy]=paymentDetailsForm([{payment_time:'2026-12-01T20:10:00Z'}])
  assert.equal(paymentTimingLabel(legacy.payment_timing),'2026-12-02 04:10:00')
  legacy.payment_timing={start:'2026-12-02',end:'2026-12-10'}
  const [payload]=paymentDetailsPayload([legacy])
  assert.equal(payload.payment_time,null)
  assert.equal(paymentTimingLabel(payload.payment_timing),'2026-12-02 至 2026-12-10')
})

test('全款只填日期，保留中转支付方式、接受人和客户凭证',()=>{
  const timing={date:'2026-12-10',transfer:{start:'2026-12-01',end:'2026-12-05',name:'同事',method:'线下支付',recipient:'demo'}}
  const form=businessPaymentForm({confirmation:{payment_timing:timing,is_paid:true,payment_option:'full',payment_account:'公司账户',proofs:'凭证'}})
  const saved=businessPaymentPayload(form)
  assert.equal(saved.full_payment_received_on,timing.date)
  assert.deepEqual(saved.confirmation.payment_timing,timing)
  assert.equal(saved.confirmation.proofs,'凭证')
  assert.match(paymentTimingLabel(timing),/线下支付 · 同事/)
})
