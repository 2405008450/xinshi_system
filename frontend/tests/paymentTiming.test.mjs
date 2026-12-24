import test from 'node:test'
import assert from 'node:assert/strict'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {paymentDetailsForm,paymentDetailsPayload} from '../src/utils/paymentDetails.js'
import {paymentTimingLabel,updatePaymentPeriod,paymentPeriodError} from '../src/utils/paymentTiming.js'
import {formatValidationErrors} from '../src/utils/errorMessages.js'

test('单日与区间切换只保留当前模式，时间不覆盖日期，中转信息保留',()=>{
  const transfer={date:'2026-12-24',method:'微信'}
  const day=updatePaymentPeriod({start:'2026-12-01',end:'2026-12-02',transfer},{date:'2026-12-24'})
  const timed=updatePaymentPeriod(day,{time:'14:15:00'})
  assert.equal(paymentPeriodError(timed),'')
  assert.equal(timed.date,'2026-12-24')
  assert.equal(timed.start,null)
  const range=updatePaymentPeriod(timed,{start:'2026-12-24',end:'2026-12-24'})
  assert.equal(range.time,null)
  assert.equal(range.date,null)
  assert.equal(range.transfer,transfer)
  assert.equal(paymentPeriodError(range),'')
  assert.match(paymentPeriodError({...range,date:timed.date}),/同时存在/)
  assert.match(paymentPeriodError({...timed,time:'25:00:00'}),/时分秒/)
  assert.match(paymentPeriodError({date:'2026-02-29'}),/日期/)
})

test('后端报错区分付款计划、实际付款和分期付款',()=>{
  const render=(...loc)=>formatValidationErrors([{loc:['body',...loc],type:'value_error',msg:'请选择付款日期'}])
  assert.match(render('payment_confirmation','payment_plan','items',0,'timing','PaymentPeriod'),/付款计划第1笔/)
  assert.match(render('payment_confirmation','payment_timing'),/实际付款/)
  assert.match(render('payment_draft',1,'payment_timing'),/付款明细第2笔/)
})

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
