import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, parse } from '@vue/compiler-sfc'
import { renderToString } from '@vue/server-renderer'
import { createSSRApp } from 'vue'
import { syncStatementCertificates } from '../src/utils/statementCertificates.js'
import { statementPresentation } from '../src/utils/statementPresentation.js'

const file = new URL('../src/components/common/CustomerStatementPaper.vue', import.meta.url)
const hooks = registerHooks({
  resolve(id, context, next) {
    if (id.startsWith('@/utils/')) return next(new URL('../src/' + id.slice(2) + '.js', import.meta.url).href, context)
    if (id === 'element-plus') return { shortCircuit: true, url: 'data:text/javascript,export const ElInput = null' }
    return next(id, context)
  },
  load(url, context, next) {
    if (!url.endsWith('.vue')) return next(url, context)
    if (url !== file.href) return { shortCircuit: true, format: 'module', source: 'export default {render:()=>null}' }
    const { descriptor, errors } = parse(readFileSync(file, 'utf8'), { filename: file.pathname })
    assert.deepEqual(errors, [])
    const { content } = compileScript(descriptor, { id: 'statement-price-summary', inlineTemplate: true })
    return { shortCircuit: true, format: 'module', source: content }
  },
})
const { default: Paper } = await import(file.href).finally(() => hooks.deregister())

const fixed = {
  pricing_mode: 'fixed', currency: 'CNY', subtotal: '1768.31', order_no: 'P1', root_id: '1',
  price_detail: true, counted_in_total: false, project_name: '项目一', student_name: '小明',
}
const summary = [
  ['original', '原价合计', '1768.31'],
  ['discount', '折扣（9折）', '-176.83'],
  ['discounted', '折后金额', '1591.48'],
  ['adjustment', '金额调整', '8.52'],
  ['final', '本项目合计', '1600.00'],
].map(([price_summary, price_label, subtotal]) => ({
  price_summary, price_label, subtotal, currency: 'CNY', counted_in_total: price_summary === 'final',
}))
const normal = { ...fixed, price_detail: false, counted_in_total: true, subtotal: '100.00', order_no: 'P2', root_id: '2', project_name: '项目二' }

function render(rows, options = {}) {
  const statement = { month: '2026-12', pending: [], settings: {}, totals: { CNY: '1700.00' }, rows, ...options }
  const app = createSSRApp(Paper, { statement })
  for (const name of ['el-checkbox', 'el-alert', 'el-form-item', 'el-input']) app.component(name, { render: () => null })
  return renderToString(app)
}

test('仅展示折扣和折后金额，保留方向合并方式、明细序号和整单合计', async () => {
  const html = await render([
    { ...fixed, direction_parent_summary: true, subtotal: null },
    { ...fixed, direction_detail: true, direction_parent_no: 'P1', direction_count: 2, language_pair: '中→英、中→法' },
    ...summary, normal,
  ])
  const text = html.replace(/<[^>]+>/g, '')
  assert.match(text, /中→英、中→法.*2 个方向合计/)
  assert.doesNotMatch(text, /待补|汇总参考|不计入合计/)
  assert.deepEqual(Array.from(html.matchAll(/statement-row-number"[^>]*>(\d+)/g), m => m[1]), ['1', '2', '3'])
  assert.deepEqual(Array.from(html.matchAll(/<tr class="statement-price-summary[^>]*>(.*?)<\/tr>/g), m => m[1].replace(/<[^>]+>/g, '')), [
    '折扣（9折）CNY -176.83', '折后金额CNY 1,591.48',
  ])
  assert.doesNotMatch(html, /本项目合计|statement-price-final/)
  assert.match(text, /合计CNY 1700\.00$/)
})

test('仅调价时只显示表尾合计，最终收费只显示一次', async () => {
  const html = await render([
    fixed, summary[0], { ...summary[3], subtotal: '0.69' }, { ...summary[4], subtotal: '1769.00' },
  ], { totals: { CNY: '1769.00' } })
  const text = html.replace(/<[^>]+>/g, '')
  assert.match(text, /合计CNY 1769\.00$/)
  assert.doesNotMatch(text, /本项目合计|原价合计|金额调整/)
  assert.doesNotMatch(html, /statement-price-summary/)
  assert.equal((text.match(/1,?769\.00/g) || []).length, 1)
})

test('固定收费单价列和学生版币种显示规则不受汇总行影响，隐藏小计时仍合并学生姓名', async () => {
  const rows = [fixed, ...summary, normal]
  const html = await render(rows, { student_statement: true })
  assert.doesNotMatch(html.split('<tfoot>')[0], /单价|CNY/)
  assert.match(html, /CNY 1700\.00/)
  const hidden = await render(rows, { student_statement: true, hidden_columns: ['subtotal'] })
  assert.doesNotMatch(hidden, /statement-price-summary|折后金额/)
  assert.match(hidden, /rowspan="2">小明/)
})

test('可编辑底稿和预览同步隐藏子客户名称、更新文件类型，底稿不混入汇总行', () => {
  const row = { ...fixed, project_name: '小明 · 证明', sub_client_name: '小明', task_id: 'a' }
  const data = { student_statement: true, rows: [row, ...summary], edit_rows: [row] }
  const result = statementPresentation(data, 'full', 'hidden')
  syncStatementCertificates(result, { id: 'a', certificateCategory: '学历证明' })
  assert.equal(result.edit_rows.length, 1)
  assert.equal(result.edit_rows[0].project_name, '证明')
  assert.equal(result.rows[0].file_type_secondary, '学历证明')
  assert.equal(result.edit_rows[0].file_type_secondary, '学历证明')
  assert.equal(row.project_name, '小明 · 证明')
})

test('母订单方向与单价按序对应，隐藏母单价格不影响独立订单', async () => {
  const rate = {currency:'CNY',unit_price:'0.59',unit_size:1}
  const parent = {...normal, pricing_mode:'aggregate',language_pair:'1. 英→法\n2. 英→德',
    parent_rates:[rate,{...rate,unit_price:'0.72'}]}
  const single = {...normal, pricing_mode:'metric',unit_price:'0.28',order_no:'P3'}
  const shown = await render([parent,single])
  assert.match(shown,/1. CNY 0.59[0]*\n2. CNY 0.72/)
  const hidden = await render([parent,single],{hidden_columns:['parent_unit_price']})
  assert.doesNotMatch(hidden,/CNY 0.59|CNY 0.72/)
  assert.match(hidden,/CNY 0.28/)
  assert.match(hidden,/英→德/)
})
