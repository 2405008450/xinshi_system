import test from 'node:test'
import assert from 'node:assert/strict'
import {proofDuration,proofStatus,reviewFields} from '../src/utils/paymentProofStatus.js'

const row={payer:{account_name:'模拟客户',amount:'123',currency:'CNY'},timestamp:'2026-12-20 10:31',review_fields:[]}
const result={transactions:[row]}
test('加载、未提取、失败、取消与未找到交易分开提示',()=>{
  for(const [job,label] of [
    [{loading:true},'加载提取记录中…'],[{},'尚未提取'],[{loadError:'断开'},'历史结果加载失败'],
    [{busy:true,waiting:true},'排队中'],[{busy:true,result},'正在提取'],
    [{cancelled:true},'已取消'],[{error:'错误',result},'提取失败'],
    [{result:{transactions:[]}},'未识别到交易'],[{result},'提取成功']
  ])assert.equal(proofStatus(job).text,label)
})
test('多笔合计复核数，缺少关键字段不能显示成功，不改变原始结果',()=>{
  const second={...row,payer:{...row.payer,account_name:null},review_fields:['transactions[1].payer.account_name','transactions[1].remarks']}
  const third={...row,timestamp:null,transaction_date:'2026-12-20'}
  assert.deepEqual(reviewFields(third,2),['transactions[2].transaction_time'])
  assert.equal(proofStatus({result:{transactions:[row,second,third]}}).text,'部分提取成功（3 项待核实）')
  assert.deepEqual(third.review_fields,[])
})
test('耗时兼容历史结果',()=>{
  assert.equal(proofDuration(null),'未记录')
  assert.equal(proofDuration(950),'950 毫秒')
  assert.equal(proofDuration(2350),'2.4 秒')
})
