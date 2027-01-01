import test from 'node:test'
import assert from 'node:assert/strict'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {paymentDetailsForm,paymentDetailsPayload} from '../src/utils/paymentDetails.js'
import {paymentTimingLabel,updatePaymentPeriod,paymentPeriodError,customerPaidAfterTransfer} from '../src/utils/paymentTiming.js'
import {formatValidationErrors} from '../src/utils/errorMessages.js'

test('中转时间只在能确定客户晚付时提示，区间重叠和同一时刻不提示',()=>{
  const date='2026-12-31',later='2027-01-01'
  const check=(transfer,manager)=>customerPaidAfterTransfer({...manager,transfer})
  assert.equal(customerPaidAfterTransfer({date}),false)
  assert.equal(check({date:later},{date}),true)
  assert.equal(check({date,time:'12:01'},{date,time:'12:00:59'}),true)
  assert.equal(check({date,time:'12:01:00.000000'},{date,time:'12:01'}),false)
  assert.equal(check({date,time:'12:01'},{date}),false)
  assert.equal(check({time:'12:01'},{date,time:'11:00'}),false)
  assert.equal(check({date},{date:later}),false)
  assert.equal(check({start:later,end:later},{start:date,end:date}),true)
  assert.equal(check({start:date,end:later},{date,time:'10:00'}),false)
  assert.equal(check({date:later},{start:date,end:later}),false)
  assert.equal(check({date:later},{start:date}),false)
})

test('全款与分期同日中转保留凭证及项目，排除界面字段和空白扩展项',()=>{
  const project={module:'translation',order_no:'TP-001',project_id:'id',client_name:'测试',project_name:'文档',received_at:null}
  const transfer={date:'2026-12-31',method:'测试工作微信',channel:'微信支付',payer_account:'测试公司微信',operator_name:'测试',proofs:'凭证',project}
  const timing={date:'2026-12-31',time:null,transfer}
  const source={...timing,remark:'',transfer:{...transfer,payer:null,remark:'',project:{...project,label:'展示文字'},expanded:true}}
  const form=businessPaymentForm({confirmation:{is_paid:true,payment_option:'full',payment_timing:source},payments:[{payment_timing:source}]})
  const saved=businessPaymentPayload(form)
  assert.deepEqual(saved.confirmation.payment_timing,timing)
  assert.deepEqual(saved.payments[0].payment_timing,timing)
  assert.equal(source.transfer.expanded,true)
  source.transfer.remark='付款备注'
  assert.equal(paymentDetailsPayload([{payment_timing:source}])[0].payment_timing.transfer.remark,'付款备注')
})

test('中转字段报错区分账号和项目，重复提示仅显示一次',()=>{
  const error=key=>({loc:['body','confirmation','payment_timing','transfer',...key],type:'extra_forbidden',msg:'内容格式不正确'})
  const text=formatValidationErrors([error(['payer_account']),error(['payer_account']),error(['project','order_no'])])
  assert.equal(text.match(/付款账户/g).length,1)
  assert.match(text,/关联项目 · 订单号/)
  assert.doesNotMatch(text,/中转付款时间/)
})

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
