import test from 'node:test'
import assert from 'node:assert/strict'
import {ledgerPaymentState,matchesLedgerPaymentStatus,ledgerPaymentStatuses} from '../src/utils/ledgerPaymentStatus.js'
import {rebatePaymentBalance} from '../src/utils/rebatePayment.js'

test('付款多选按或匹配，兼容历史单选和清空',()=>{
  assert.deepEqual(ledgerPaymentStatuses('deposit'),['deposit'])
  assert.equal(matchesLedgerPaymentStatus({payment_status:'mid'},['unpaid','mid']),true)
  assert.equal(matchesLedgerPaymentStatus({payment_status:'full'},['unpaid','mid']),false)
  assert.equal(matchesLedgerPaymentStatus({payment_status:'full'},[]),true)
  for(const state of ['unpaid','deposit','mid','full']) {
    assert.equal(matchesLedgerPaymentStatus({payment_status:state},['partial']),['deposit','mid'].includes(state))
  }
  assert.equal(matchesLedgerPaymentStatus({payment_status:'full',payment_difference:{CNY:'-10'}},['deposit','full_mismatch']),true)
  assert.equal(matchesLedgerPaymentStatus({payment_status:'full',payment_difference:{CNY:'0'}},['deposit','full_mismatch']),false)
})
test('项目和独立账单的付款阶段均可识别',()=>{
  assert.equal(ledgerPaymentState({paid_full:true}),'full')
  assert.equal(ledgerPaymentState({received_totals:{USD:'20'}}),'deposit')
  assert.equal(ledgerPaymentState({payload:{payment_registration:{confirmation:{},payments:[{stage_type:'mid',actual_amount:'30'}]}}}),'mid')
  assert.equal(ledgerPaymentState({payload:{settlement:{payment_status:'unrecorded'}}}),'unpaid')
})
test('返点余额按币种精确计算，兼容保存值及状态切换',()=>{
  assert.deepEqual(rebatePaymentBalance({CNY:'280',USD:'0.30'},'partial',{CNY:100,USD:'0.10'}),{
    paid:{CNY:'100.00',USD:'0.10'},remaining:{CNY:'180.00',USD:'0.20'},
  })
  assert.equal(rebatePaymentBalance({CNY:'280'},'unpaid',{CNY:100}).remaining.CNY,'280.00')
  assert.equal(rebatePaymentBalance({CNY:'280'},'full',{CNY:100}).remaining.CNY,'0.00')
  assert.equal(rebatePaymentBalance({CNY:'280'},'partial',{CNY:300}).remaining.CNY,'-20.00')
})
