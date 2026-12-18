import test from 'node:test'
import assert from 'node:assert/strict'
import { readStatement } from '../src/views/technology/openRouterStatement.js'

const sample = [
  'as_of,balance_usd\n2026-06-01,9.20',
  'date,source_time,topup_usd\n2026-05-01,00:00,10',
  ...Object.entries({
    credits_usage: '0.900001', byok_usage: '2.099999', total_usage: '3',
    byok_request_count: '8', tokens_prompt: '45', tokens_completion: '12'
  }).map(([key, value]) => 'date__month,' + key + ',request_count\n2026-05-01,' + value + ',10')
]

test('only credits affect balance and combined counts appear once', () => {
  const s = readStatement(sample)
  assert.equal(s.credits, 900001)
  assert.equal(s.byok, 2099999)
  assert.equal(s.difference, 100001)
  assert.equal(s.platformRequests, 2)
  assert.equal(s.byokRequests, 8)
  assert.equal(s.input + s.output, 57)
  assert.deepEqual(readStatement(sample.slice().reverse()), s)
})

test('reject duplicate metrics, dates, mismatched totals and counts', () => {
  for (const files of [
    [...sample.slice(0,-1), sample[2]],
    sample.map(s => s.replace('2026-06-01', '2026-02-30')),
    sample.map(s => s.replace('0.900001', '1.00')),
    sample.map(s => s.replace('8,10', '11,10')),
    sample.map(s => s.replace('45,10', '45,11')),
    sample.map(s => s + (s.includes('tokens_prompt') ? '\n2026-05-01,45,10' : ''))
  ]) assert.throws(() => readStatement(files))
})

import { buildOpenRouterSyncPayload } from '../src/views/technology/openRouterStatement.js'

test('OpenRouter 对账同步载荷：仅取 Credits Usage，充值按日期时间和金额去重', () => {
  const data = {
    rows: [
      { month: '2026-12', credits_usage: 1206047553, byok_usage: 10292921307, platformRequests: 137342, byok_request_count: 1056246, requests: 1193588, tokens_prompt: 2022673885, tokens_completion: 779547154 }
    ],
    transactions: [
      { day: '2026-10-01', time: '09:30', amount: 25000000 },
      { day: '2026-10-01', time: '14:20', amount: 25000000 }
    ]
  }
  const first = buildOpenRouterSyncPayload(data, [])
  assert.equal(first.usage.length, 1)
  assert.equal(first.usage[0].cost, 1206.0476)
  assert.equal(first.usage[0].requests, 137342)
  assert.equal(first.usage[0].input_tokens, 2022673885)
  assert.equal(first.topups.length, 2)

  // 同一天不同时间的同金额充值不会被误去重；已同步过的会被跳过
  const second = buildOpenRouterSyncPayload(data, [{ topup_date: '2026-10-01', amount: 25, note: 'OpenRouter 充值 09:30' }])
  assert.equal(second.topups.length, 1)
  assert.equal(second.topups[0].note, 'OpenRouter 充值 14:20')
})

import { apiCardView, expandByok, readByokModels, byokProvider, groupByok } from '../src/views/technology/openRouterStatement.js'

test('BYOK cards isolate providers, keep unsplit months and never duplicate the platform', () => {
  const source = { id: 'combined', name: 'OpenRouter BYOK', status: '使用中' }
  const platform = { id: 'platform', provider: 'OpenRouter' }
  const rows = [
    { endpoint_id: source.id, month: '2026-03', byokProvider: 'Google', cost: 8, requests: 114 },
    { endpoint_id: source.id, month: '2026-04', byokProvider: 'Azure', cost: 3, requests: 5 },
    { endpoint_id: source.id, month: '2026-04', byokProvider: 'Google', cost: 2, requests: 4 },
    { endpoint_id: platform.id, month: '2026-03', cost: 1, requests: 24 }
  ]
  const { cards, usage } = apiCardView([source, platform], rows)
  assert.deepEqual(cards.map(c => c.provider), ['Google', 'Azure', 'OpenRouter'])
  assert.equal(cards[0].sourceEndpoint, source)
  assert.equal(cards[1].coveredMonths.has('2026-03'), true)
  assert.equal(cards[1].coveredMonths.has('2026-02'), false)
  assert.deepEqual(cards.map(c => usage.filter(u => u.endpoint_id === c.id).reduce((n,u) => n + u.requests, 0)), [118, 5, 24])
  assert.equal(usage.reduce((n,u) => n + u.cost, 0), 14)
  assert.equal(rows[0].endpoint_id, source.id)
  const partial = apiCardView([source, platform], [...rows, {endpoint_id: source.id, month:'2026-02', cost: 7}])
  assert.equal(partial.cards.find(c => c.id === source.id).last_month, '2026-02')
  assert.equal(partial.usage.length, 5)
  assert.deepEqual(apiCardView([source], []).cards, [source])
})
import { costEntries } from '../src/views/technology/aiReport.js'

const detailFiles = ['byok_usage', 'byok_request_count'].map((field, idx) => [
  'date__month,model,' + field + ',request_count',
  ...[['Gemini Flash', '1.000001', 3], ['GPT-5', '0.999998', 4], ['DeepSeek V3', '0.1', 1]]
    .map(([name, usd, count]) => '2026-05-01,' + name + ',' + (idx ? count : usd) + ',20')
].join('\n'))

test('BYOK 依模型归属，合并行仅在对账匹配时替换，金额和请求数守恒', () => {
  const data = readStatement(sample)
  const models = readByokModels(data, detailFiles)
  assert.deepEqual(groupByok(models,'provider').map(g => g.name), ['Google','Azure','DeepSeek'])
  assert.equal(byokProvider('OpenAI/gpt-oss-120b'), 'Azure')
  assert.equal(byokProvider('AI Studio'), 'Google')
  assert.equal(byokProvider('Vertex AI'), 'Google')
  assert.equal(byokProvider('unknown'), '其他')
  const { byokCombined } = buildOpenRouterSyncPayload(data)
  const row = { ...byokCombined[0], endpoint_id: 1 }
  const endpoints = [{ id: 1, provider: 'OpenRouter', name: 'OpenRouter BYOK（Vertex / Azure）' }]
  const usage = expandByok([row], endpoints, models)
  assert.equal(usage.length, 3)
  assert.equal(usage.reduce((s,u) => s + u.requests,0), 8)
  assert.equal(usage.reduce((s,u) => s + Math.round(u.cost * 1e6),0), 2100000)
  assert.ok(usage.every(u => u.input_tokens === null && u.output_tokens === null))
  assert.deepEqual(costEntries({ endpoints, usage }).map(e => e.provider), ['Google','Azure','DeepSeek'])
  for (const changed of [{cost: 2}, {requests: 9}, {model: '其他'}, {currency: 'CNY'}]) {
    const original = [{...row, ...changed}]
    assert.deepEqual(expandByok(original, endpoints, models), original)
  }
})

test('缺失、重复或金额不一致的 BYOK 明细不允许导入', () => {
  for (const bad of [[detailFiles[0]], [detailFiles[0],detailFiles[0]], detailFiles.map(f => f.replace('1.000001','1.01')), detailFiles.map(f => f.replace('GPT-5,4','GPT-5,5'))]) {
    assert.throws(() => readByokModels(readStatement(sample), bad))
  }
})

import { sumByCurrency } from '../src/views/technology/aiUsage.js'
test('模型金额先求和再展示，保留小额 BYOK 费用', () => {
  assert.deepEqual(sumByCurrency([0.004,0.004,0.000093].map(amount => ({currency:'USD',amount}))), [{currency:'USD',amount:0.008093}])
})
