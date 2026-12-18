import test from 'node:test'
import assert from 'node:assert/strict'
import { parseDelimited, autoMap, aggregateUsage, toMonth } from '../src/views/technology/aiApiImport.js'

test('OpenRouter 逐条明细 CSV：自动识别列、换算香港时间并按项目与模型汇总', () => {
  const csv = [
    'generation_id,created_at,cost_total,tokens_prompt,tokens_completion,model_permaslug,provider_name,app_name,api_key_name',
    'g1,2026-11-30T17:00:00Z,0.5,1000,200,anthropic/claude-sonnet-4,Anthropic,翻译引擎,main',
    'g2,2026-11-30T15:59:00Z,0.25,500,100,anthropic/claude-sonnet-4,Anthropic,翻译引擎,main',
    'g3,2026-12-02T01:00:00Z,"1,000.5",10,5,google/gemini-pro,Google,"标注, 预处理",main'
  ].join('\n')
  const table = parseDelimited(csv)
  assert.equal(table.rows.length, 3)
  const map = autoMap(table.header)
  assert.equal(table.header[map.project], 'app_name')
  assert.equal(table.header[map.model], 'model_permaslug')
  assert.equal(table.header[map.cost], 'cost_total')
  assert.equal(map.requests, -1)
  const { items, rowLevel } = aggregateUsage(table, map)
  assert.ok(rowLevel)
  // 17:00Z 即香港时间 12 月 1 日凌晨，记入 12 月
  assert.deepEqual(items.map(i => [i.month, i.project, i.model, i.cost, i.input_tokens, i.requests]), [
    ['2026-11', '翻译引擎', 'anthropic/claude-sonnet-4', 0.25, 500, 1],
    ['2026-12', '标注, 预处理', 'google/gemini-pro', 1000.5, 10, 1],
    ['2026-12', '翻译引擎', 'anthropic/claude-sonnet-4', 0.5, 1000, 1]
  ])
})

test('GCP 账单导出：Cost 与 Credits 相抵，按账单月份与项目汇总；Excel 粘贴同样可用', () => {
  const tsv = [
    'Invoice month\tProject name\tService description\tSKU description\tUsage amount\tCost ($)\tCredits ($)',
    '202611\txinshi-ai\tVertex AI\tGemini 2.5 Pro Input\t1200000\t15.00\t-5.00',
    '202611\txinshi-ai\tVertex AI\tGemini 2.5 Pro Output\t300000\t30.00\t0',
    '202612\txinshi-ai\tVertex AI\tGemini 2.5 Pro Input\t100\t1.5\t'
  ].join('\n')
  const table = parseDelimited(tsv)
  const map = autoMap(table.header)
  assert.equal(table.header[map.cost], 'Cost ($)')
  assert.equal(table.header[map.credits], 'Credits ($)')
  assert.equal(table.header[map.project], 'Project name')
  const merged = aggregateUsage(table, map, { byModel: false })
  assert.deepEqual(merged.items.map(i => [i.month, i.project, i.cost, i.requests]), [['2026-11', 'xinshi-ai', 40, null], ['2026-12', 'xinshi-ai', 1.5, null]])
  assert.equal(toMonth('2026/3/5'), '2026-03')
  const noDate = aggregateUsage({ header: ['项目', '费用'], rows: [['A', '3'], ['A', '2']] }, { date: -1, project: 0, model: -1, input: -1, output: -1, requests: -1, cost: 1, credits: -1, currency: -1 }, { fallbackMonth: '2026-12' })
  assert.deepEqual(noDate.items.map(i => [i.month, i.cost]), [['2026-12', 5]])
})
