import test from 'node:test'
import assert from 'node:assert/strict'
import {computed} from 'vue'
import {formatAmountDecimals,formatFinanceAmount,readFinanceAmountSettings,saveFinanceAmountSettings} from '../src/utils/financeAmountDisplay.js'

test('金额显示精确四舍五入，补零且不将未填金额变成0',()=>{
 assert.equal(formatAmountDecimals('9007199254740993.125',2),'9007199254740993.13')
 assert.equal(formatAmountDecimals('-1.235',2),'-1.24')
 assert.equal(formatAmountDecimals('-0.001',2),'0.00')
 assert.equal(formatAmountDecimals('1.999',0),'2')
 assert.equal(formatAmountDecimals('10',4),'10.0000')
 assert.equal(formatAmountDecimals('5.5',0),'6')
 assert.equal(formatAmountDecimals('-5.5',0),'-6')
 assert.equal(formatAmountDecimals('0.1234567',6),'0.123457')
 assert.equal(formatAmountDecimals('1.2345649999996e0',5),'1.23456')
 assert.equal(formatAmountDecimals('5e-7',6),'0.000001')
 assert.equal(formatAmountDecimals('.125',2),'0.13')
 assert.equal(formatAmountDecimals(null,2),'-')
 assert.equal(formatAmountDecimals('',2),'-')
 assert.equal(formatAmountDecimals('invalid',2),'-')
})

test('招聘默认两位，偏好实时生效且按账号隔离，四类默认两位并四舍五入',()=>{
 const storage=new Map([['user_id','alice']])
 globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
 assert.equal(readFinanceAmountSettings().recruitment,2)
 for(const module of ['translation','interpretation','annotation','recruitment'])assert.equal(formatFinanceAmount('8.125',module),'8.13')
 assert.equal(formatFinanceAmount('8.1','recruitment',6),'8.10')
 assert.equal(formatFinanceAmount('8.1','translation',3),'8.10')
 assert.equal(formatFinanceAmount('8.125','annotation'),'8.13')
 const live=computed(()=>formatFinanceAmount('8.1','recruitment'))
 assert.equal(live.value,'8.10')
 saveFinanceAmountSettings({recruitment:4})
 assert.equal(live.value,'8.1000')
 storage.set('user_id','bob')
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.10')
 storage.set('user_id','alice')
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.1000')
 saveFinanceAmountSettings({recruitment:20})
 assert.equal(formatFinanceAmount('8.1','recruitment'),'8.10')
 delete globalThis.localStorage
})
