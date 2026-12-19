import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, parse } from '@vue/compiler-sfc'
import { createRenderer, h, nextTick, ref } from 'vue'

const file = new URL('../src/components/common/DeferredFinanceSelect.vue', import.meta.url)
const hooks = registerHooks({
  load(url, context, next) {
    if (url !== file.href) return next(url, context)
    const { descriptor, errors } = parse(readFileSync(file, 'utf8'))
    assert.deepEqual(errors, [])
    const { content } = compileScript(descriptor, { id: 'finance-select', inlineTemplate: true })
    return { shortCircuit: true, format: 'module', source: content }
  },
})
const { default: DeferredSelect } = await import(file.href).finally(() => hooks.deregister())

function mount(deferEditor, disabled = false) {
  const calls = [], value = ref(false)
  const renderer = createRenderer({
    createElement: tag => ({tag}), createText: text => ({text}), createComment: () => ({}),
    patchProp: (el, key, _, next) => { el[key] = next },
    insert: (el, parent) => { parent.child = el; el.parent = parent },
    parentNode: el => el.parent, nextSibling() {}, remove() {}, setElementText: (el, text) => { el.text = text },
  })
  const app = renderer.createApp({
    render: () => h(DeferredSelect, {
      deferEditor, disabled, displayLabel: value.value ? '需' : '无需', 'aria-label': '是否需发票',
      modelValue: value.value, 'onUpdate:modelValue': v => { value.value = v },
      onChange: v => calls.push(['save', v]),
    }, () => { calls.push('options'); return [] }),
  })
  app.component('el-select', {
    emits: ['update:modelValue', 'change'],
    setup(_, { expose, slots, emit }) {
      calls.push('mount')
      expose({focus: () => calls.push('focus')})
      return () => h('select', {choose(v) { emit('update:modelValue', v); emit('change', v) }}, slots.default())
    },
  })
  const root = {}
  app.mount(root)
  return {root, calls, value}
}

test('笔译财务下拉框初始只显示当前选项，首次点击即聚焦并保留布尔值与保存事件', async () => {
  const {root, calls, value} = mount(true)
  assert.deepEqual(calls, [])
  assert.equal(root.child.tag, 'button')
  assert.equal(root.child.child.text, '无需')
  assert.equal(root.child['aria-label'], '是否需发票')
  await root.child.onClick()
  assert.deepEqual(calls, ['mount','options','focus'])
  const select = root.child
  select.choose(true)
  await nextTick()
  assert.equal(root.child, select)
  assert.equal(value.value, true)
  assert.deepEqual(calls.filter(Array.isArray), [['save',true]])
})

test('保存中不可激活，未开启延迟加载的窗口仍直接显示下拉框', async () => {
  const {root, calls} = mount(true, true)
  assert.equal(root.child.disabled, true)
  await root.child.onClick()
  assert.deepEqual(calls, [])
  assert.equal(mount(false).root.child.tag, 'select')
})
