import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const source = readFileSync(new URL('../src/utils/chatWorkStatus.js', import.meta.url), 'utf8')
const label = runInNewContext(source.replace('export function ', 'function ') + ';workStatusLabel')

test('显示班次名称和实际时段，不仅在悬浮提示中提供', () => {
  assert.equal(label({workState:'working',shiftLabel:'早班',shiftPeriods:['09:00–12:00','13:30–18:30']}), '早班 · 09:00–12:00、13:30–18:30 · 工作时间')
  assert.equal(label({workState:'flexible',shiftLabel:'灵活班次',shiftPeriods:[]}), '灵活班次')
})

test('旧接口缺少排班字段、未排班与暂不可用分别显示', () => {
  assert.equal(label(undefined, true), '班次检测中')
  assert.equal(label({desktopOnline:true}), '班次信息未返回')
  assert.equal(label({workState:'unknown'}), '班次暂不可用')
  assert.equal(label({workState:'unscheduled'}), '未排班')
  assert.equal(label({workState:'on_leave'}), '请假中')
  assert.equal(label({workState:'lunch_break',shiftLabel:'早班'}), '早班 · 当班 · 午休中')
})
