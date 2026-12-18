import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, parse } from '@vue/compiler-sfc'
import { renderToString } from '@vue/server-renderer'
import { createSSRApp, h } from 'vue'

const file = new URL('../src/components/common/IncomingNoticeGroup.vue', import.meta.url)
const hooks = registerHooks({
  load(url, context, next) {
    if (url !== file.href) return next(url, context)
    const { descriptor, errors } = parse(readFileSync(file, 'utf8'), { filename: file.pathname })
    assert.deepEqual(errors, [])
    const { content } = compileScript(descriptor, { id: 'incoming-notices', inlineTemplate: true })
    return { shortCircuit: true, format: 'module', source: content }
  },
})
const { default: NoticeGroup } = await import(file.href).finally(() => hooks.deregister())

// 保留同一个 setup 闭包，触发真实按钮回调后再次渲染，避免 SSR 重建组件时重置展开状态。
function renderNotices(props, slots) {
  let render
  const component = { ...NoticeGroup, setup: (...args) => render ??= NoticeGroup.setup(...args) }
  return async () => {
    const buttons = []
    const app = createSSRApp({ render: () => h(component, props, slots) })
    app.component('el-button', {
      setup: (_, ctx) => () => {
        buttons.push(ctx.attrs.onClick)
        return h('button', ctx.slots.default?.())
      },
    })
    const html = await renderToString(app)
    return { html, buttons, rows: html.match(/流水\d+-\d+/g) || [] }
  }
}

function groups(...counts) {
  return new Map(counts.map((count, i) => [
    '提示类别' + i, Array.from({ length: count }, (_, j) => '流水' + i + '-' + j),
  ]))
}

test('五组 1、2、3、9、1 条提示合计预览两条，一个按钮展开其余 14 条并可收起', async () => {
  const notices = groups(1, 2, 3, 9, 1)
  const render = renderNotices({ groups: notices })
  const collapsed = await render()
  assert.deepEqual(collapsed.rows, ['流水0-0', '流水1-0'])
  assert.match(collapsed.html, /提示类别1（2）/)
  assert.doesNotMatch(collapsed.html, /提示类别[234]/)
  assert.equal(collapsed.buttons.length, 1)
  assert.match(collapsed.html, /aria-expanded="false"/)
  assert.match(collapsed.html, /展开其余\s*14\s*条/)
  assert.match(collapsed.html, /class="notice-toggle across-groups"/)
  assert.equal(collapsed.html.match(/class="preview-line"/g)?.length, 2)
  collapsed.buttons[0]()
  const expanded = await render()
  assert.deepEqual(expanded.rows, [...notices.values()].flat())
  for (const [title, items] of notices) assert.ok(expanded.html.includes(title + '（' + items.length + '）'))
  assert.equal(expanded.buttons.length, 1)
  assert.match(expanded.html, /aria-expanded="true"/)
  assert.match(expanded.html, /收起/)
  assert.equal(expanded.html.match(/class="preview-line"/g)?.length, 2)
  expanded.buttons[0]()
  assert.deepEqual((await render()).rows, collapsed.rows)
})

test('空分组、只有一条、跨组合计两条或单组恰好两条均不需要展开', async () => {
  for (const notices of [groups(), groups(0), groups(1), groups(1, 0, 1), groups(2)]) {
    const { html, buttons, rows } = await renderNotices({ groups: notices })()
    assert.deepEqual(rows, [...notices.values()].flat())
    assert.equal(buttons.length, 0)
    assert.doesNotMatch(html, /提示类别\d+（0）/)
    if (!rows.length) assert.equal(html.replace(/<!--.*?-->/g, '').trim(), '')
  }
})

test('单个 title 和 items 仍支持作用域插槽，展开后传入原始对象', async () => {
  const items = [...groups(3).values()][0].map((name, key) => ({ key, name }))
  const render = renderNotices({ title: '近似客户', items }, { default: ({ item }) => h('b', item.name) })
  const first = await render()
  assert.match(first.html, /近似客户/)
  assert.match(first.html, /class="notice-toggle"/)
  assert.match(first.html, /<b>流水0-0<\/b>/)
  assert.deepEqual(first.rows, ['流水0-0', '流水0-1'])
  assert.equal(first.buttons.length, 1)
  first.buttons[0]()
  assert.deepEqual((await render()).rows, items.map(item => item.name))
})
