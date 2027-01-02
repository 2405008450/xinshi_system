import test from 'node:test'
import assert from 'node:assert/strict'
import {restorePaymentField,proofSuggestion,proofPatch,customerProofSuggestion} from '../src/utils/paymentProofFill.js'
import {updatePaymentPeriod,paymentPeriodError} from '../src/utils/paymentTiming.js'

const tx={payer:{amount:'-123.45',currency:'人民币',account_number:'经理微信'},
  payee:{account_name:'公司微信'},transaction_date:'2026/12/31',transaction_time:'12:03'}
const read=(changes={})=>proofSuggestion([{transactions:[{...tx,...changes}]}],['公司微信'],'截图')
const empty={warnings:[]}

test('赵震锋收款时按支付宝凭证识别渠道，保留银行卡和待复核限制',()=>{
  const account='公司（赵震锋）支付宝'
  const suggest=(type,bank,review=[])=>proofSuggestion([{document_type:type,transactions:[
    {...tx,payee:{account_name:'赵震锋',bank_name:bank},review_fields:review}
  ]}],[account,'赵震锋中行'],'水单').account
  assert.equal(suggest('支付宝支付成功凭证'),account)
  assert.equal(suggest('支付成功凭证','Alipay'),account)
  assert.equal(suggest('支付成功凭证'),'')
  assert.equal(suggest('支付宝支付成功凭证','中国银行'),'')
  assert.equal(suggest('支付宝',null,['transactions[0].payee.account_name']),account)
})
const apply=options=>proofPatch({customer:read(),manager:empty,code:'CNY',source:'customer',...options})

test('多张客户水单精确合计，更新手填金额但不混用时间',()=>{
  const suggest=extra=>customerProofSuggestion([{transactions:[tx]},{transactions:[{
    ...tx,transaction_time:'16:15',payer:{amount:'56.55',currency:'人民币'},...extra}]}],['公司微信'],'客户水单')
  const customer=suggest({})
  assert.equal(customer.count,2)
  assert.deepEqual(apply({customer}).patch,{amount:180,method:'公司微信',timing:{date:'2026-12-31'}})
  assert.equal(apply({customer,amount:250}).patch.amount,180)
  assert.equal(suggest({review_fields:['transactions[0].payer.amount']}).cents,18000)
  assert.equal(suggest({payer:{amount:'56.55',currency:'USD'}}).cents,undefined)
})

test('收款户名与财付通银行同时符合时匹配店铺公司微信，无需可读账号',()=>{
  const payee={account_name:'广州信实翻译服务有限公司',bank_name:'财付通支付科技有限公司'}
  const suggest=(changes={},review_fields=[])=>proofSuggestion(
    [{transactions:[{...tx,payee:{...payee,...changes},review_fields}]}],['LULU微信','店铺公司微信'],'截图')
  const customer=suggest({account_number:null},['transactions[0].payee.account_number'])
  assert.equal(apply({customer}).patch.method,'店铺公司微信')
  assert.equal(apply({modern:true,timing:{transfer:{channel:'微信支付'}},source:'manager',manager:customer}).patch.method,'店铺公司微信')
  assert.equal(apply({customer,method:'LULU微信'}).patch.method,'店铺公司微信')
  assert.equal(suggest({bank_name:'财付通支付\n科技有限公司'}).account,'店铺公司微信')
  assert.equal(suggest({bank_name:'其他银行'}).account,'')
  assert.equal(suggest({account_name:'其他公司'}).account,'')
  assert.equal(suggest({account_number:'LULU微信'}).account,'')
  assert.equal(suggest({},['transactions[0].payee.bank_name']).account,'店铺公司微信')
})

for (const alias of ['琴姐','Vicky Lu','Vicky Lu (**锋)','Vicky Lu（＊＊锋）']) test(`仅收款户名${alias}对应 LULU微信，保留人工选择和冲突复核`,()=>{
  const suggest=(payee,extra={})=>proofSuggestion([{transactions:[{...tx,payee,...extra}]}],
    ['LULU微信','店铺公司微信'],'截图')
  const customer=suggest({account_name:alias})
  assert.equal(apply({customer}).patch.method,'LULU微信')
  assert.deepEqual(apply({customer,method:'LULU微信'}).warnings,[])
  assert.equal(apply({modern:true,timing:{transfer:{channel:'微信支付'}},source:'manager',manager:customer}).patch.method,'LULU微信')
  const manual=apply({customer,method:'店铺公司微信'})
  assert.equal(manual.patch.method,'LULU微信')
  assert.equal(manual.changes[0].before,'店铺公司微信')
  assert.equal(suggest({account_name:alias,account_number:'店铺公司微信'}).account,'')
  assert.equal(suggest({account_name:alias+'工作室'}).account,'')
  assert.equal(suggest({account_name:'Vicky Lu (**华)'}).account,'')
  assert.equal(suggest({account_number:alias}).account,'')
  assert.equal(suggest({}, {payer:{...tx.payer,account_name:alias}}).account,'')
  assert.equal(suggest({account_name:alias},{review_fields:['transactions[0].payee.account_name']}).account,'LULU微信')
})

test('收款账号星号逐位比对，普通和中转付款均适用',()=>{
  const full='13800001234'
  const suggest=(number,accounts=[full],selected='',review_fields=[])=>proofSuggestion(
    [{transactions:[{...tx,payee:{account_number:number},review_fields}]}],accounts,'截图',selected)
  const customer=suggest('138＊***1234')
  assert.equal(apply({customer}).patch.method,full)
  const via={modern:true,timing:{transfer:{channel:'微信支付'}},customer}
  assert.equal(apply(via).patch.timing.transfer.method,full)
  assert.equal(apply({...via,source:'manager',manager:customer}).patch.method,full)
  assert.equal(read({payee:{account_name:'公*微信'}}).account,'公司微信')
  assert.deepEqual(apply({customer,method:'138****1234'}).warnings,[])
  assert.equal(suggest(full,['138****1234']).account,'138****1234')
  for (const masked of ['138***1234','138****1235','***********','138[UNK]1234']) {
    assert.equal(suggest(masked).account,'')
  }
  assert.equal(suggest('138****1234',[full],'',['transactions[0].payee.account_number']).account,full)
  const options=[full,'13899991234']
  assert.equal(suggest('138****1234',options).account,'')
  assert.equal(suggest('138****1234',options,full).account,full)
  assert.ok(!read({payer:{...tx.payer,account_number:'经理*信'}}).payer)
})

test('截图明确上下午时按24小时回填，无标识保留原时间',()=>{
  for (const [transaction_time,expected] of [['02:15','02:15:00'],['下午2:15','14:15:00'],
    ['2:15 PM','14:15:00'],['12:15 AM','00:15:00'],['12:15 PM','12:15:00'],['13:15 PM',undefined]]) {
    assert.equal(read({transaction_time}).time,expected)
    assert.equal(read({transaction_time,transaction_date:null}).time,expected)
    assert.equal(read({timestamp:'2026-12-31 '+transaction_time}).time,expected)
  }
})

test('无日期优先付款消息时间，仅缺时间时用状态栏时钟待复核',()=>{
  const message=transaction_time=>proofSuggestion([{screen_time:'14:19',transactions:[
    {...tx,transaction_date:null,transaction_time}
  ]}],['公司微信'],'截图')
  const customer=message('14:15')
  const timing=apply({customer}).patch.timing
  assert.deepEqual(timing,{time:'14:15:00'})
  assert.match(paymentPeriodError(timing),/补填付款日期/)
  const completed=updatePaymentPeriod(timing,{date:'2026-12-31'})
  assert.equal(completed.time,'14:15:00')
  assert.equal(paymentPeriodError(completed),'')
  assert.equal(updatePaymentPeriod({}, {time:'14:15:00'}).time,'14:15:00')
  assert.equal(apply({customer:message(null)}).patch.timing.time,'14:19:00')
  assert.equal(apply({customer:message('24:15')}).patch.timing,undefined)
  assert.equal(apply({customer,timing:{date:'2026-12-31'}}).patch.timing.time,'14:15:00')
  assert.equal(apply({customer,timing:{time:'15:00:00'}}).patch.timing.time,'14:15:00')
  assert.equal(apply({customer,timing:{start:'2026-12-01',end:'2026-12-31'}}).patch.timing,undefined)
  const via={timing:{transfer:{channel:'微信支付'}},modern:true,customer}
  assert.equal(apply(via).patch.timing.transfer.time,'14:15:00')
  assert.equal(apply({...via,source:'manager',manager:customer}).patch.timing.time,'14:15:00')
})

test('主动提取可覆盖，保留付款区间，历史结果不回填',()=>{
  assert.deepEqual(apply().patch,{amount:123.45,method:'公司微信',timing:{date:'2026-12-31',time:'12:03:00'}})
  assert.deepEqual(apply({source:null}).patch,{})
  const result=apply({timing:{start:'2026-12-01',end:'2026-12-02'},method:'其他',amount:10})
  assert.deepEqual(result.patch,{amount:123.45,method:'公司微信'})
  assert.equal(result.warnings.length,1)
})
test('中转两侧独立，金额不同提示具体差额',()=>{
  const timing={transfer:{channel:'微信支付'}}
  const customer=apply({timing,modern:true}).patch
  assert.equal(customer.timing.transfer.method,'公司微信')
  assert.equal(customer.timing.date,undefined)
  const result=apply({timing:customer.timing,modern:true,source:'manager',
    manager:read({payer:{...tx.payer,amount:'123.40'},timestamp:'2026-12-31T17:02:33Z'})})
  assert.equal(result.patch.amount,undefined)
  assert.equal(result.patch.timing.date,'2027-01-01')
  assert.equal(result.patch.timing.time,'01:02:33')
  assert.equal(result.patch.timing.transfer.payer_account,'经理微信')
  assert.equal(result.patch.method,'公司微信')
  assert.match(result.warnings.join(' '),/相差 0.05/)
})
test('可解析的待复核字段补空白，多交易不写入',()=>{
  const customer=read({review_fields:['transactions[0].payer.amount','transactions[0].transaction_time'],payee:{account_name:'*微信'}})
  assert.deepEqual(apply({customer}).patch,{amount:123.45,timing:{date:'2026-12-31',time:'12:03:00'}})
  assert.deepEqual(apply({customer:proofSuggestion([{transactions:[tx,tx]}],[],'截图')}).patch,{})
  const manager=read({payer:{...tx.payer,account_number:'621XXX1234',account_name:'王某'}})
  const result=apply({source:'manager',modern:true,manager,timing:{transfer:{channel:'银行转账'}}})
  assert.equal(result.patch.timing.transfer.payer_account,undefined)
  assert.match(result.warnings.join(' '),/付款账户不明确/)
})

test('逐项恢复保留其他字段，后续人工修改不得被过期恢复覆盖',()=>{
  const current={amount:88,method:'原账户',timing:{date:'2026-12-10',time:'11:10:00'}}
  const {patch,changes}=apply(current)
  assert.equal(changes.length,4)
  const next={...current,...patch}
  for(const change of changes){
    const undo=restorePaymentField(next,{...change,source:'customer'},false)
    Object.assign(next,undo)
    assert.equal(restorePaymentField(next,{...change,source:'customer'},false),undefined)
  }
  assert.deepEqual(next,current)
  const manager=read()
  const via=apply({modern:true,manager,source:'manager',timing:{transfer:{payer_account:'旧账户',date:'2026-10-01'}}})
  const payer=via.changes.find(c=>c.kind==='payer')
  const restored=restorePaymentField(via.patch,{...payer,source:'manager'},true)
  assert.equal(restored.timing.transfer.payer_account,'旧账户')
  assert.equal(restored.timing.transfer.date,'2026-10-01')
  assert.equal(restored.timing.time,'12:03:00')
})
