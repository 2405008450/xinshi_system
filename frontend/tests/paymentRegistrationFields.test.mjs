import test from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
import {readFileSync} from 'node:fs'
import {shallowReactive,computed,ref,watch,effectScope} from 'vue'
import {paymentConfirmationForm,fixFirstDepositStage,clearPaymentSelection,switchPaymentSelection} from '../src/utils/paymentConfirmation.js'
import {paymentDetailsForm,paymentDetailsPayload,paymentDetailsSignature} from '../src/utils/paymentDetails.js'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {clearFinanceForm} from '../src/utils/clearFinanceForm.js'
import {formatFinanceAmount,saveClientAmountSettings} from '../src/utils/financeAmountDisplay.js'

test('进账核对分期使用进度款编号回显，表单不将核对期次写回付款计划',()=>{
  for(const source of [{incoming_matched:true,mid_no:2},{incomingMatched:true,midNo:2}]){
    const draft=paymentDetailsForm([{stage_type:'mid',...source}])
    assert.equal(draft[0].incoming_matched,true)
    assert.equal(draft[0].mid_no,2)
    assert.equal(draft[0].stage_no,1)
    assert.equal('mid_no' in paymentDetailsPayload(draft)[0],false)
  }
})

function editor(t,props={matchOrders:[],canConfirm:true}){
  const scope=effectScope();t.after(()=>scope.stop())
  const form=ref({paymentConfirmation:paymentConfirmationForm({isPaid:true,paymentOption:'deposit'}),paymentDraft:[]})
  const emitted=[]
  const ctx={form,shallowReactive,computed,ref,watch,paymentConfirmationForm,fixFirstDepositStage,clearPaymentSelection,emitted,formatFinanceAmount,
    // 金额与付款状态的 VM 测试不挂载界面；提示事件由独立组件负责。
    usePaymentNotice:()=>({}),
    defineProps:()=>props,defineEmits:()=>(...args)=>emitted.push(args)}
  vm.createContext(ctx)
  const source=readFileSync(new URL('../src/components/common/PaymentRegistrationFields.vue',import.meta.url),'utf8')
  const script=source.split('<script setup>')[1].split('</script>')[0].replace(/^import .*$/gm,'').replace(/^const form=defineModel.*$/gm,'')
  scope.run(()=>vm.runInContext(script,ctx))
  return ctx
}

test('客户付款金额按各自小数位显示，保留分币种实收原值',t=>{
  const store=new Map([['user_id','payment-display']])
  const original=Object.getOwnPropertyDescriptor(globalThis,'localStorage')
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:key=>store.get(key),setItem:(key,value)=>store.set(key,value)}})
  t.after(()=>{if(original)Object.defineProperty(globalThis,'localStorage',original);else delete globalThis.localStorage})
  saveClientAmountSettings('client-A',{total:0})
  saveClientAmountSettings('client-B',{total:4})
  const props={clientId:'client-A',module:'translation',currencyOptions:['CNY','USD'],matchOrders:[],canConfirm:true}
  const ctx=editor(t,props)
  const payments=[{currency:'CNY',actual_amount:1.55},{currency:'USD',actual_amount:3.25}]
  ctx.form.value.paymentDraft=payments
  assert.equal(ctx.total('actual_amount'),'CNY 2 / USD 3')
  props.clientId='client-B'
  assert.equal(ctx.total('actual_amount'),'CNY 1.5500 / USD 3.2500')
  assert.deepEqual(payments.map(row=>row.actual_amount),[1.55,3.25])
})

test('价格窗口取消全款和分期确认，已进账核对的全款不可清除',async t=>{
  const ctx=editor(t)
  const source=readFileSync(new URL('../src/components/common/PaymentRegistrationFields.vue',import.meta.url),'utf8')
  assert.doesNotMatch(source,/确认全款|确认付款|待行政与财务部确认|confirm-payment/)
  const full={isPaid:true,paymentOption:'full',fullPaymentAmount:100,fullMatchStatus:'matched',receiptProofs:'银行 · 交易时间 2026-12-17'}
  for(const data of [{incomingMatched:true},{incoming_matched:true}]){
    const confirmation=paymentConfirmationForm({...full,...data})
    ctx.form.value={paymentConfirmation:confirmation,paymentDraft:[]}
    ctx.updateConfirmation(clearPaymentSelection(confirmation))
    assert.equal(ctx.form.value.paymentConfirmation.isPaid,true)
    assert.equal(clearFinanceForm(ctx.form.value).paymentConfirmation.fullPaymentAmount,100)
    assert.equal(await switchPaymentSelection(confirmation,'deposit',{confirm:assert.fail}),null)
    assert.equal(ctx.emitted.length,0)
  }
  ctx.form.value.paymentConfirmation=paymentConfirmationForm(full)
  assert.equal(ctx.confirmPayment,undefined)
})

test('工行只关联原付款，核实提示从笔译和其他项目读取但不回写表单',()=>{
  const incoming={payment_id:'translation:project:id:full',stage_label:'全款',amount:'87.00',currency:'EUR',transaction_currency:'EUR',
    transaction_amount:'86.00',difference_reason:'已核实差额',reviewed_at:'2026-12-17T12:00:00+08:00'}
  const original={confirmation:{is_paid:true,payment_option:'full',full_payment_amount:'87.00',
    receipt_proofs:'原收款凭证',payment_account:'赵震锋工行'},payments:[]}
  const expected=businessPaymentPayload(businessPaymentForm(original))
  const form=businessPaymentForm({confirmation:{...original.confirmation,incoming_reviews:[incoming]}})
  const [review]=form.paymentConfirmation.incomingReviews
  assert.equal(review.paymentId,incoming.payment_id)
  assert.equal(review.differenceReason,'已核实差额')
  assert.equal(review.transactionAmount,'86.00')
  assert.equal(review.transactionCurrency,'EUR')
  assert.equal(form.paymentConfirmation.incomingMatched,false)
  assert.deepEqual(businessPaymentPayload(form),expected)
  form.paymentConfirmation=paymentConfirmationForm({...original.confirmation,incomingReviews:[{
    paymentId:'detail',stageLabel:'第1次进度款',reason:'已系统自动匹配但存疑',transactionAmount:'87.00'}]})
  assert.equal(form.paymentConfirmation.incomingReviews[0].stageLabel,'第1次进度款')
  assert.equal(form.paymentConfirmation.incomingReviews[0].transactionCurrency,'CNY')
  assert.deepEqual(businessPaymentPayload(form),expected)
})

test('招行人工核对并列显示原币登记、人民币进账和当时汇率差额，不回写折合额',()=>{
  const original={confirmation:{is_paid:true,payment_option:'full',full_payment_currency:'USD',full_payment_amount:'100.00'}}
  const conversion={day:'2026-12-15',rate:'7.3000',converted:'730.00',gap:'3.00'}
  const review={currency:'USD',amount:'100.00',transaction_currency:'CNY',transaction_amount:'733.00',conversion}
  const form=businessPaymentForm({confirmation:{...original.confirmation,incoming_reviews:[review]}})
  const [result]=form.paymentConfirmation.incomingReviews
  assert.deepEqual(result.conversion,conversion)
  assert.notEqual(result.conversion,conversion)
  assert.deepEqual([result.currency,result.amount,result.transactionCurrency,result.transactionAmount],['USD','100.00','CNY','733.00'])
  assert.deepEqual(businessPaymentPayload(form),businessPaymentPayload(businessPaymentForm(original)))
})

test('美元进账保留明细币种，历史人民币定金与美元进度款分别合计',t=>{
  const ctx=editor(t)
  const confirmation=paymentConfirmationForm({is_paid:true,payment_option:'deposit',incoming_matched:true,full_payment_currency:'USD'})
  const paymentDraft=paymentDetailsForm([
    {stage_type:'deposit',currency:'CNY',actual_amount:'21.10'},
    {stage_type:'mid',incoming_matched:true,currency:'USD',actual_amount:'32.80'},
    {stage_type:'final',incoming_matched:true,currency:'USD',actual_amount:'10.21'}
  ])
  ctx.form.value={paymentConfirmation:confirmation,paymentDraft}
  assert.equal(ctx.total('actual_amount'),'CNY 21.10 / USD 43.01')
  assert.deepEqual(businessPaymentPayload(ctx.form.value).payments.map(row=>row.currency),['CNY','USD','USD'])
  assert.equal('currency' in paymentDetailsPayload(paymentDraft)[0],false)
  ctx.form.value.paymentDraft[2].currency='EUR'
  assert.equal(ctx.total('actual_amount'),'CNY 21.10 / USD 32.80 / EUR 10.21')
})

test('仅锁定银行关联的分次付款行，保留首笔进度款和普通付款的操作',async t=>{
  const ctx=editor(t)
  const form=businessPaymentForm({confirmation:{is_paid:true,payment_option:'deposit',incoming_matched:true},payments:[
    {id:'incoming',incoming_matched:true,stage_type:'mid',actual_amount:88},
    {id:'manual',stage_type:'mid',actual_amount:30}
  ]})
  ctx.form.value=form
  const [linked,manual]=form.paymentDraft
  ctx.ensureFirstDeposit()
  assert.equal(linked.stage_type,'mid')
  assert.equal(ctx.confirmPayment,undefined)
  ctx.removePayment(0)
  assert.equal(ctx.form.value.paymentDraft.length,2)
  ctx.removePayment(1)
  assert.equal(ctx.form.value.paymentDraft.length,1)
  assert.equal(ctx.form.value.paymentDraft[0].id,'incoming')
  assert.equal(clearFinanceForm(ctx.form.value).paymentDraft[0].id,'incoming')
  const payload=businessPaymentPayload(ctx.form.value)
  assert.equal('incoming_matched' in payload.confirmation,false)
  assert.equal('incoming_matched' in payload.payments[0],false)
  assert.equal(paymentDetailsForm([{incomingMatched:true}])[0].incoming_matched,true)
})

test('价格窗口定金明细保留首条定金、分期增删、累计实付与尾款核对',t=>{
  const ctx=editor(t),form=ctx.form.value
  assert.equal(form.paymentDraft.length,1);assert.equal(form.paymentDraft[0].stage_type,'deposit')
  form.paymentDraft[0].actual_amount=100;ctx.addPayment()
  assert.equal(form.paymentDraft[1].stage_type,'mid')
  form.paymentDraft[1].stage_type='final';form.paymentDraft[1].actual_amount=200;ctx.syncFromDetails()
  assert.equal(form.paymentConfirmation.fullPaymentSource,'details')
  assert.equal(form.paymentConfirmation.fullPaymentAmount,300)
  ctx.removePayment(1)
  assert.equal(form.paymentDraft.length,1);assert.equal(form.paymentConfirmation.fullPaymentAmount,null)
  ctx.updateConfirmation(clearPaymentSelection(form.paymentConfirmation))
  assert.equal(form.paymentDraft.length,0);assert.equal(form.paymentConfirmation.isPaid,false)
})

test('不同阶段和重复阶段共用连续期次，切换全款清除明细',t=>{
  const ctx=editor(t),form=ctx.form.value
  ctx.addPayment();form.paymentDraft[1].stage_type='deposit'
  ctx.addPayment()
  assert.deepEqual(Array.from(form.paymentDraft,row=>row.stage_no),[1,2,3])
  ctx.removePayment(1)
  assert.deepEqual(Array.from(form.paymentDraft,row=>row.stage_no),[1,2])
  ctx.updateConfirmation({...form.paymentConfirmation,paymentOption:'full',replaceDetails:true,fullPaymentAmount:300})
  assert.equal(form.paymentDraft.length,0)
  assert.equal(form.paymentConfirmation.fullPaymentAmount,300)
})

test('明细往返保留零金额与ID，按UTC+8传输且不修改原始数据',()=>{
  const source=[{id:'payment-1',stageType:'deposit',stageNo:1,actualAmount:'0.00',plannedAmount:null,paymentTime:'2026-11-10T10:30:00Z',paymentMethod:'现金'}]
  const form=paymentDetailsForm(source)
  assert.equal(form[0].actual_amount,0);assert.equal(form[0].payment_time,'2026-11-10 18:30:00')
  const payload=paymentDetailsPayload(form)
  assert.equal(payload[0].payment_time,'2026-11-10T18:30:00+08:00')
  assert.equal(payload[0].planned_amount,null);assert.equal(payload[0].id,'payment-1')
  assert.equal(source[0].actualAmount,'0.00')
  assert.equal(paymentDetailsSignature(form),paymentDetailsSignature(payload))
})

test('各条明细的截图备注相互独立、随明细提交，凭证单独存在也触发切换确认',async t=>{
  const ctx=editor(t),form=ctx.form.value
  form.paymentDraft[0].proofs='定金截图及备注';ctx.addPayment()
  assert.equal(form.paymentDraft[1].proofs,'')
  form.paymentDraft[1].proofs='中期截图及备注'
  assert.equal(form.paymentDraft[0].proofs,'定金截图及备注')
  const payload=paymentDetailsPayload(form.paymentDraft)
  assert.deepEqual(Array.from(payload,item=>item.proofs),['定金截图及备注','中期截图及备注'])
  let prompted=false
  await switchPaymentSelection(form.paymentConfirmation,'full',{payments:payload,confirm:async()=>{prompted=true}})
  assert.equal(prompted,true)
})
