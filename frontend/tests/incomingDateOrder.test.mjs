import test from 'node:test'
import assert from 'node:assert/strict'
import { incomingDateOrder } from '../src/utils/incomingDateOrder.js'

test('周五进账先排当天至周三，再排周末至周一，最后列更早来单', () => {
  const order = incomingDateOrder('2026-12-18T17:00:00+08:00')
  const list = [21, 15, 16, 20, 19, 18, 17].map(n => ({ date: '2026-12-' + n }))
  assert.deepEqual(list.sort(order).map(r=>Number(r.date.slice(-2))), [18,17,16,19,20,21,15])
})

test('周一回看两个工作日含周末，付款区间按最近一天排序', () => {
  const order = incomingDateOrder('2026-12-21')
  const payment = (start_date,end_date=start_date) => ({registration:{start_date,end_date}})
  const items = [payment(),payment('2026-12-16'),payment('2026-12-22'),payment('2026-12-17'),payment('2026-12-10','2026-12-23')]
  assert.deepEqual([...items].sort(order), [...items].reverse())
})
