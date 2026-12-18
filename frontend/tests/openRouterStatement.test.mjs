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

test('OpenRouter BYOK 同步：合并汇总与按比例拆分为 Vertex (Gemini) / Azure (GPT) 金额与请求数精确守恒', () => {
  const data = {
    rows: [
      { month: '2026-12', credits_usage: 1000000, byok_usage: 100000003, platformRequests: 10, byok_request_count: 99, requests: 109, tokens_prompt: 1000, tokens_completion: 500 }
    ],
    transactions: []
  }
  const res = buildOpenRouterSyncPayload(data, [], { vertexRatio: 60 })
  assert.equal(res.byokCombined.length, 1)
  assert.equal(res.byokCombined[0].cost, 100)
  assert.equal(res.byokCombined[0].input_tokens, null)
  assert.equal(res.byokVertex.length, 1)
  assert.equal(res.byokAzure.length, 1)
  assert.equal(Math.round((res.byokVertex[0].cost + res.byokAzure[0].cost) * 10000) / 10000, 100)
  assert.equal(res.byokVertex[0].requests + res.byokAzure[0].requests, 99)
  assert.equal(res.byokVertex[0].project, 'Vertex AI (Gemini)')
  assert.equal(res.byokAzure[0].project, 'Azure OpenAI (GPT)')
})
