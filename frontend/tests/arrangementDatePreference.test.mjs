import test from 'node:test'
import assert from 'node:assert/strict'
import {arrangementDefaultDate,readArrangementDateOffset,arrangementDatePreferenceKey} from '../src/utils/arrangementDatePreference.js'

test('默认日期按UTC+8换日，昨天今天明天覆盖跨年、月末和闰年',()=>{
 const now=new Date('2026-12-31T16:01:00Z')
 assert.equal(arrangementDefaultDate(-1,now),'2026-12-31')
 assert.equal(arrangementDefaultDate(0,now),'2027-01-01')
 assert.equal(arrangementDefaultDate(1,now),'2027-01-02')
 assert.equal(arrangementDefaultDate(-1,new Date('2024-03-01T00:00:00Z')),'2024-02-29')
 assert.equal(arrangementDefaultDate(0,new Date('2026-12-02T15:59:00Z')),'2026-12-02')
})
test('账号隔离，旧配置缺失或损坏沿用明天，今天0不会被默认值覆盖',()=>{
 const store=new Map(),storage={getItem:key=>store.get(key)??null}
 assert.equal(readArrangementDateOffset(storage,'a'),1)
 store.set(arrangementDatePreferenceKey('a'),'0');store.set(arrangementDatePreferenceKey('b'),'-1')
 assert.equal(readArrangementDateOffset(storage,'a'),0);assert.equal(readArrangementDateOffset(storage,'b'),-1)
 store.set(arrangementDatePreferenceKey('a'),'"0"');assert.equal(readArrangementDateOffset(storage,'a'),1)
 store.set(arrangementDatePreferenceKey('a'),'bad');assert.equal(readArrangementDateOffset(storage,'a'),1)
})
