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
  assert.ok(due('invoice',12))
  assert.ok(due('price',19))
  assert.ok(!due('price',24))
  assert.ok(due('price',26))
})

for(const kind of ['price','invoice','payment'])test(kind+' 前十天、按周提醒日和每周仅一次，按账号隔离',()=>{
  const due=calendar()
  for(let i=1;i<=55;i++){
    const show=i<=10||[17,24,31,38,45,52].includes(i)
    assert.equal(due(kind,i),show)
    assert.equal(due(kind,i+0.99),show&&i<42)
  }
  assert.equal(due(kind,55,'B'),true)
  assert.equal(due(kind,56,'B'),true)
})
