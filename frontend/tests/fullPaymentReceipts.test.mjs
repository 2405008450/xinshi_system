import test from 'node:test'
import assert from 'node:assert/strict'
import {paymentConfirmationForm,paymentConfirmationPayload,clearPaymentSelection} from '../src/utils/paymentConfirmation.js'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {ref,computed} from 'vue'
import {randomUUID} from 'node:crypto'

test('分笔全款保留原始凭证，汇总一次，各笔时间和支付方式单独回显',()=>{
  const value=ref(paymentConfirmationForm({isPaid:true,paymentOption:'full',paymentAccount:'支付宝',
    fullPaymentAmount:330,paymentTiming:{date:'2026-12-09',time:'15:36'},proofs:'凭证一'}))
  const ctx={value,computed,createUuid:randomUUID,incomingMatched:ref(false),emit:(_,v)=>{value.value=v}}
  const src=readFileSync(new URL('../src/components/common/PaymentConfirmationFields.vue',import.meta.url),'utf8')
  vm.runInNewContext(src.slice(src.indexOf('const partsLocked='),src.indexOf('function fillProof(')),ctx)
  ctx.splitFull()
  ctx.changePart(0,{actual_amount:230})
  ctx.changePart(1,{actual_amount:100,payment_method:'微信',payment_timing:{date:'2026-12-09',time:'16:01'},proofs:'凭证二'})
  const saved=paymentConfirmationPayload(value.value)
  assert.equal(saved.full_payment_amount,330)
  assert.equal(saved.payment_timing,null)
  assert.equal(saved.full_receipts[0].proofs,'凭证一')
  assert.equal(saved.full_receipts[1].payment_timing.time,'16:01')
  assert.notEqual(saved.full_receipts[0].id,saved.full_receipts[1].id)
  const payload=businessPaymentPayload(businessPaymentForm({confirmation:saved}))
  assert.deepEqual(payload.confirmation.full_receipts,saved.full_receipts)
  assert.equal(clearPaymentSelection(value.value).fullReceipts.length,0)
})

test('关闭母单改价提示不保存，恢复汇总只能清除当前订单的上级',async()=>{
  const src=readFileSync(new URL('../src/utils/parentCharge.js',import.meta.url),'utf8')
  let action='close'
  const ctx={ElMessageBox:{confirm:async()=>{if(action!=='confirm')throw action}}}
  vm.runInNewContext(src.replace(/^import .*$/m,'').replaceAll('export ',''),ctx)
  const root={id:'root',priceAggregate:true,totalAdjustment:{exclTax:230},children:[{id:'child'}]}
  assert.equal(await ctx.parentChargeChoice(root,'child'),null)
  action='cancel'
  assert.equal((await ctx.parentChargeChoice(root,'child')).join(','),'root')
  assert.equal((await ctx.parentChargeChoice(root,'root')).length,0)
  action='confirm'
  assert.equal((await ctx.parentChargeChoice(root,'child')).length,0)
})
