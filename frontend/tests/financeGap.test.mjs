import assert from 'node:assert/strict'
import test from 'node:test'
import {formatFinanceGap,formatFinanceGapMoney} from '../src/utils/financeGap.js'
import {saveFinanceAmountSettings,saveClientAmountSettings,formatFinanceAmount,financeSummaryModule} from '../src/utils/financeAmountDisplay.js'

test('核对使用指定客户精度，舍入会掩盖的差额额外标明原值', t=>{
  const values=new Map([['user_id','gap-test']])
  globalThis.localStorage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)}
  t.after(()=>{delete globalThis.localStorage})
  const customer={clientId:'A'}
  saveFinanceAmountSettings({translation:{total:0},annotation:{total:3}})
  assert.equal(formatFinanceAmount('357.75','translation',null,'-','total',customer),'358')
  assert.equal(formatFinanceGap('0.25','translation',customer),'0（实际差额 0.25）')
  assert.equal(formatFinanceGap('0.00','translation',customer),'0')
  assert.equal(formatFinanceGap('1.10','translation',customer),'1（实际差额 1.10）')
  assert.equal(formatFinanceGap('0.25',financeSummaryModule(['translation','annotation']),customer),'0.250')
  saveClientAmountSettings(customer,{total:2,subtotal:1})
  for(const type of ['translation','interpretation','annotation','recruitment','all','multi']){
    assert.equal(formatFinanceGap('0.25',type,customer),'0.25')
    assert.equal(formatFinanceGap('-0.2500',type,customer),'-0.25')
    assert.equal(formatFinanceGapMoney({CNY:'-0.04'},type,'-',customer,'subtotal'),'CNY 0.0（实际差额 -0.04）')
    assert.equal(formatFinanceGap(null,type,customer),'-')
  }
})
