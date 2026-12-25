import test from 'node:test'
import assert from 'node:assert/strict'
import { ref } from 'vue'
import { useSelectConfirmation } from '../src/components/common/selectConfirmation.js'

for (const [kind, original, value] of [
  ['select', 0, 2], ['select', ['a'], ['a', 'b']],
  ['virtual', 'a', 'b'], ['cascader', ['root', 'a'], ['root', 'b']],
]) test(`${kind} 临时选择仅在确认时更新业务值 ${JSON.stringify(original)}`, async () => {
  const events = []
  const attrs = { modelValue: original, 'onUpdate:modelValue': value => events.push(['update', value]), onChange: value => events.push(['change', value]) }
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

test('关闭后不提交临时选择，外部重新打开读取最新值', () => {
  const events = [], attrs = { modelValue: ['a'], 'onUpdate:modelValue': value => events.push(value) }
  const selection = useSelectConfirmation(ref({ expanded: true }), attrs, 'select')
  selection.begin()
  selection.update(['b'])
  selection.dispose()
  assert.deepEqual(events, [])
  assert.deepEqual(attrs.modelValue, ['a'])
})
