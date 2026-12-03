import test from 'node:test'
import assert from 'node:assert/strict'
import {statementPeriods,statementPeriodLabel,statementMergePrompt} from '../src/utils/statementPeriods.js'
test('跨月份跨账期提示逐项列出关联，不把月份和账期做错误组合',()=>{
 const boards=[{statement:{months:['2026-10']},period_number:1},{statement:{months:['2026-11']},period_number:2}]
 const text=statementMergePrompt(boards)
 assert.ok(text.includes('2026-10 · 第 1 期、2026-11 · 第 2 期'))
 assert.ok(text.includes('每个项目均关联上述全部账期'))
 assert.ok(text.includes('合并账期'))
 assert.ok(text.includes('不会因关联多个账期而重复计算'))
 const merged={billingPeriods:[{month:'2026-10',periodNumber:1},{month:'2026-11',periodNumber:2}]}
 assert.equal(statementPeriods(merged).length,2)
 assert.equal(statementPeriodLabel(merged),'2026-10 · 第 1 期、2026-11 · 第 2 期')
})
