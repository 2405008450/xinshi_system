import test from 'node:test'
import assert from 'node:assert/strict'
import {noticeDue} from '../src/utils/financeOpeningNotice.js'

function calendar(){
  const values = new Map()
  const storage = {getItem:key=>values.get(key),setItem:(k,v)=>values.set(k,v)}
  return (kind,day,user='A')=>{
    values.set('user_id',user)
    return noticeDue(kind,new Date(Date.parse('2026-12-24T16:00:00Z') + (day-1)*86400000),storage)
  }
}

test('价格提醒按香港自然日跨年计算，连续10天后第17天再提醒',()=>{
  const due=calendar()
  for(let i=1;i<=24;i++){
    const expected=i<=10 || i===17 || i===24
    assert.equal(due('price',i),expected)
    assert.equal(due('price',i),expected)
  }
})

test('未打开也计入自然日，两个窗口、不同人员独立计时',()=>{
  const due=calendar()
  assert.ok(due('price',1))
  assert.ok(!due('price',11))
  assert.ok(due('invoice',11))
  assert.ok(due('price',11,'B'))
  assert.ok(!due('invoice',12))
  assert.ok(due('price',19))
  assert.ok(!due('price',24))
  assert.ok(due('price',26))
})

test('发票只在提醒日显示，香港零点切换，错过顺延',()=>{
  const due=calendar()
  assert.ok(due('invoice',1))
  assert.ok(due('invoice',1.999))
  assert.ok(!due('invoice',2))
  assert.ok(!due('invoice',7.999))
  assert.ok(due('invoice',8))
  assert.ok(due('invoice',18))
  assert.ok(!due('invoice',22))
})
