import test from 'node:test'
import assert from 'node:assert/strict'
import {paymentStatusFilterOptions, paymentStatusLabel, paymentConfirmationLabel, paymentConfirmationForm,
  possibleDepositRefund, paymentOptions, switchPaymentSelection} from '../src/utils/paymentConfirmation.js'
import {businessPaymentForm,businessPaymentPayload} from '../src/utils/businessFinancePayment.js'
import {matchesLedgerPaymentStatus,ledgerPaymentState} from '../src/utils/ledgerPaymentStatus.js'
import {buildFinanceAuditRows,arrangeFinanceAuditRows,arrangeCollectionRows,auditFieldValue} from '../src/utils/financeAuditRows.js'

const code='full_deposit_refund',label='已付全款（可能需退定金）'
const refund={possible_deposit_refund:true,deposit_amount:'20.00',prior_received:'20.00'}
const full={is_paid:true,payment_option:'full',full_payment_amount:'100.00',full_payment_currency:'CNY'}

test('可能需退定金是全款筛选项，不增加人工登记方式，不影响差额筛选',()=>{
  assert.deepEqual(paymentStatusFilterOptions.filter(item=>item.value===code),[{value:code,label}])
  assert.equal(paymentOptions.some(item=>item.value===code),false)
  for(const row of [
    {...refund,payment_status:'full'},
    {possibleDepositRefund:true,paymentStatus:'full'},
    {paymentConfirmation:{incomingMatched:{target:{possibleDepositRefund:true}}}},
    {payload:{payment_registration:{confirmation:{...full,incoming_matched:{target:refund}}}}},
    {payment_registration:{payments:[{incoming_matched:{target:refund}}]}},
  ]){
    assert.equal(paymentStatusLabel(row),label)
    assert.equal(ledgerPaymentState(row),'full')
    for(const selected of [code,'paid','full',['unpaid',code]])assert.equal(matchesLedgerPaymentStatus(row,selected),true)
    for(const selected of ['unpaid','partial','deposit','mid','full_mismatch'])assert.equal(matchesLedgerPaymentStatus(row,selected),false)
    assert.equal(matchesLedgerPaymentStatus({...row,payment_difference:{CNY:'20.00'}},'full_mismatch'),true)
  }
  for(const row of [{payment_status:'full'},{paymentStatus:'mid'},{incoming_matched:true,deposit_amount:'20.00'},
    {incoming_matched:{target:refund,stage:'mid'}},{incoming_matched:{target:refund,registered_link:true}}]){
    assert.equal(matchesLedgerPaymentStatus(row,code),false)
  }
})

test('付款详情保留原定金与本次进账，锁定已核对付款，提交时不回写系统标记',async()=>{
  const registration={confirmation:{...full,...refund,incoming_matched:true},
    payments:[{stage_type:'deposit',actual_amount:'20.00',currency:'CNY'}]}
  const form=businessPaymentForm(registration)
  const confirmation=paymentConfirmationForm(form.paymentConfirmation)
  assert.equal(confirmation.depositAmount,'20.00')
  assert.equal(confirmation.priorReceived,'20.00')
  assert.equal(confirmation.fullPaymentAmount,100)
  assert.equal(form.paymentDraft[0].actual_amount,20)
  assert.equal(paymentConfirmationLabel(confirmation).startsWith(label),true)
  assert.equal(await switchPaymentSelection({...full,incoming_matched:{target:refund}},'deposit',{confirm:assert.fail}),null)
  const payment=businessPaymentForm({confirmation:full,payments:[{incoming_matched:{target:refund},actual_amount:100}]})
  assert.equal(payment.paymentDraft[0].incoming_matched,true)
  assert.equal(possibleDepositRefund(payment.paymentConfirmation),true)
  assert.equal(payment.paymentConfirmation.depositAmount,'20.00')
  for(const value of [form,payment]){
    assert.doesNotMatch(JSON.stringify(businessPaymentPayload(value)),/possible_deposit_refund|possibleDepositRefund|deposit_amount|prior_received/)
  }
})

test('四类项目查账及追账可筛选需核实定金的全款，合并部分付款时保留提醒',()=>{
  const unit=(id,status,flag=false)=>({id,client_id:'c1',payment_status:status,
    possible_deposit_refund:flag,ledger_payment_label:status==='full'?'已付全款':'未付款',
    audit_projects:[{id,client_id:'c1',statement_required:true,payment_method:'individual'}]})
  for(const module of ['translation','interpretation','annotation','recruitment']){
    const source=[unit('unpaid','unpaid'),unit('ordinary','full'),unit('refund','full',true)]
    const rows=buildFinanceAuditRows(source,{module,combineUnbilled:false})
    const filtered=buildFinanceAuditRows(source,{module,statuses:[code]})
    assert.deepEqual(filtered.map(row=>row.id),['refund'])
    assert.equal(auditFieldValue(filtered[0],'paymentStatus'),label)
    for(const arrange of [arrangeFinanceAuditRows,arrangeCollectionRows]){
      assert.deepEqual(arrange(rows,{paymentStatus:[code]}).map(row=>row.id),['refund'])
      assert.equal(arrange(rows,{paymentStatus:['full']}).length,2)
    }
    const grouped=buildFinanceAuditRows(source,{module,combineUnbilled:true})
    assert.equal(grouped.length,1)
    assert.equal(auditFieldValue(grouped[0],'paymentStatus'),'部分已付款（可能需退定金）')
    assert.equal(arrangeFinanceAuditRows(grouped,{paymentStatus:[code]}).length,1)
    assert.notEqual(ledgerPaymentState(grouped[0].statusRow),'full')
  }
})
