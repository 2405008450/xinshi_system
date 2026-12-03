import test from 'node:test'
import assert from 'node:assert/strict'
import {statementMonthLabel} from '../src/utils/statementFormatting.js'

test('月份合并显示、非连续月份、跨年及自定义说明',()=>{
 for(const [month,label] of [
  ['2026-10 · 未分账期','2026年10月'],
  ['2026-10 · 未分账期、2026-11 · 未分账期（合并账期）','2026年10-11月'],
  ['2026-10、2026-11、2026-12（合并账单）','2026年10-12月份'],
  ['2026-10、2026-12','2026年10、12月'],
  ['2026-12、2027-01','2026年12月、2027年1月'],
  ['2026-10、2026-11 · 第 2 期','2026年10-11月 · 第2期'],
  ['客户约定结算月份','客户约定结算月份'],
 ])assert.equal(statementMonthLabel({month}),label)
})
test('编号账期保留对应月份且不修改原始数据',()=>{
 const data={month:'2026-10 · 第 1 期、2026-11 · 未分账期（合并账期）',billing_periods:[{month:'2026-10',period_number:1},{month:'2026-11',period_number:null}]},before=JSON.stringify(data)
 assert.equal(statementMonthLabel(data),'2026年10月 · 第1期、2026年11月')
 assert.equal(JSON.stringify(data),before)
})
