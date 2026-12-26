import test from 'node:test'
import assert from 'node:assert/strict'
import { nextTick, ref } from 'vue'
import { useSelectConfirmation } from '../src/components/common/selectConfirmation.js'

for (const [kind, original, value] of [
  ['select', 0, 2], ['select', ['a'], ['a', 'b']],
  ['virtual', 'a', 'b'], ['cascader', ['root', 'a'], ['root', 'b']],
]) test(`${kind} 单选直接提交，多选等待确认 ${JSON.stringify(original)}`, async () => {
  const events = []
  const attrs = { modelValue: original, multiple: kind === 'select' && Array.isArray(original), 'onUpdate:modelValue': value => events.push(['update', value]), onChange: value => events.push(['change', value]) }
  const selection = useSelectConfirmation(ref({ expanded: true, togglePopperVisible() {} }), attrs, kind)
  selection.begin()
  selection.update(value)
  selection.change(value)
  assert.deepEqual(events, [])
  assert.deepEqual(attrs.modelValue, original)
  await selection.confirm()
  assert.deepEqual(events, [['update', value], ['change', value]])
  selection.dispose()
})

test('单选左键选项直接生效，不需要额外 Enter', async () => {
  const events = [], attrs = { modelValue: 0, 'onUpdate:modelValue': value => events.push(value) }
  const selection = useSelectConfirmation(ref({ expanded: true }), attrs, 'select')
  selection.begin()
  selection.update(2)
  selection.change(2)
  await nextTick()
  assert.deepEqual(events, [2])
  assert.equal(selection.active.value, false)
  selection.dispose()
})

test('关闭后不提交临时选择，外部重新打开读取最新值', () => {
  const events = [], attrs = { modelValue: ['a'], multiple: true, 'onUpdate:modelValue': value => events.push(value) }
  const selection = useSelectConfirmation(ref({ expanded: true }), attrs, 'select')
  selection.begin()
  selection.update(['b'])
  selection.dispose()
  assert.deepEqual(events, [])
  assert.deepEqual(attrs.modelValue, ['a'])
})
