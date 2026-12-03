import test from 'node:test'
import assert from 'node:assert/strict'
import {readFinanceNoteDefaults,saveFinanceNoteDefaults,useFinanceNoteDefault,useFinanceNoteSelection,financeNoteValue} from '../src/utils/financeNotePreferences.js'
test('四类项目默认内部说明、设置实时生效并按账号隔离',()=>{
  const original=Object.getOwnPropertyDescriptor(globalThis,'localStorage'),values=new Map()
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,String(value)),removeItem:key=>values.delete(key)}})
  try{
    localStorage.setItem('user_id','first')
    assert.deepEqual(Object.values(readFinanceNoteDefaults()),['internal','internal','internal','internal'])
    const selected=useFinanceNoteDefault('recruitment')
    assert.equal(selected.value,'internal')
    const row=useFinanceNoteSelection('recruitment','project-1'),ledgerRow=useFinanceNoteSelection('recruitment','project-1')
    row.value='customer';assert.equal(ledgerRow.value,'customer')
    saveFinanceNoteDefaults({recruitment:'customer',interpretation:'customer',annotation:'invalid'})
    assert.equal(selected.value,'customer')
    assert.equal(readFinanceNoteDefaults().translation,'internal')
    localStorage.setItem('user_id','second')
    assert.equal(readFinanceNoteDefaults().recruitment,'internal')
    localStorage.setItem('user_id','first')
    assert.equal(readFinanceNoteDefaults().recruitment,'customer')
    localStorage.setItem('finance-note-defaults:first','invalid json')
    assert.equal(readFinanceNoteDefaults().recruitment,'internal')
  }finally{if(original)Object.defineProperty(globalThis,'localStorage',original);else delete globalThis.localStorage}
})
test('财务主表与查账追账兼容四类项目字段，说明内容不串用',()=>{
  const snake={payload:{explanation:'内部价格',settlement:{customer_explanation:'客户费用'}}}
  assert.equal(financeNoteValue(snake,'internal'),'内部价格')
  assert.equal(financeNoteValue(snake,'customer'),'客户费用')
  const camel={explanation:'内部确认',customerExplanation:'客户确认'}
  assert.equal(financeNoteValue(camel,'customer'),'客户确认')
  assert.equal(financeNoteValue({explanation:'',payload:{explanation:'旧缓存'}},'internal'),'')
  assert.equal(financeNoteValue({},'customer'),'')
})
