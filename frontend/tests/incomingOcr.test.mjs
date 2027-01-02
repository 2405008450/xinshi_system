import test from 'node:test'
import assert from 'node:assert/strict'
import {amountEvidence,timeEvidence,timeParts,payerUncertain,displayRow,updateTip} from '../src/utils/incomingOcr.js'
import {matchesIncomingEntry} from '../src/utils/incomingEntrySearch.js'

test('新规则展示仅用于当前行的阅读和检索，保留原核对和提交数据',()=>{
  const row=Object.freeze({payer:'',reason:'待核实',comparison_ref:'original',
    display_update:{payer:'B.STANISLAV',comparison_ref:'display'}})
  assert.equal(updateTip,'12.24晚按新规则的调整')
  assert.equal(displayRow(row).comparison_ref,'display')
  assert.equal(matchesIncomingEntry(row,'stanislav'),true)
  assert.equal(row.payer,'')
  assert.equal(row.comparison_ref,'original')
  for(const key of ['archived_override','excluded','duplicate_of','duplicate_payment']){
    assert.equal(displayRow({...row,[key]:true}).payer,'')
  }
})

test('店铺收款两处金额一致，时间残缺也能分别展示和检索',()=>{
  const row=Object.freeze({shop_payment_amount:'16.24',shop_actual_amount:'16.24',
    shop_evidence:{time:[{text:'2024-12-1513:12:O8'}]}})
  assert.deepEqual(timeParts(row),{read:'2024-12-15 13:12',uncertain:'秒 O8'})
  assert.deepEqual(amountEvidence(row).map(f=>[f.text,f.warn]),[['16.24',false],['16.24',false]])
  assert.ok(matchesIncomingEntry(row,'16.24 13:12'))
  assert.equal(amountEvidence({...row,shop_actual_amount:'16.25'}).every(f=>f.warn),true)
})

test('单笔与列表渠道保留时间碎片，不补零、不替换有效时间',()=>{
  for(const evidence of [{abc_evidence:{time:'2024-12-15'}},{boc_evidence:{time:'2024-12-15'}},
    {icbc_evidence:{time:[{text:'2024-12-15'}]}},{ocr_time_text:'2024-12-15'}]){
    assert.deepEqual(timeParts(evidence),{read:'2024-12-15',uncertain:'时分未识别'})
    assert.equal(timeEvidence({...evidence,at:'2024-12-15T13:12:08+08:00'}),'')
  }
  for(const raw of ['2024-02-30 14:10','13:2?','2099-12-12 09:09'])assert.deepEqual(timeParts({ocr_time_text:raw}),{uncertain:raw})
  assert.equal(payerUncertain({reason:'对方户名不完整'}),true)
  assert.equal(amountEvidence({ocr_amount_text:'12.?0'})[0].warn,true)
  assert.equal(amountEvidence({ocr_income:'16.24',recognition_issue:'交易时间缺失或无效'})[0].warn,false)
})

test('核对窗口与列表使用相同的残缺日期和时分，保留缺失部分',async()=>{
  const {partialTransactionTime}=await import('../src/utils/incomingOcr.js')
  assert.equal(partialTransactionTime({ocr_time_text:'2020-12-28'}),'2020-12-28（时分待核实）')
  assert.equal(partialTransactionTime({}, {comparison_day:'2026-12-28'}),'2026-12-28（时分待核实）')
  assert.equal(partialTransactionTime({ocr_time_text:'09:15'}),'09:15（日期待核实）')
  assert.equal(partialTransactionTime({ocr_time_text:'2020-02-30'}),'')
})
