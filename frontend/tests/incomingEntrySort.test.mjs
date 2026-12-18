import assert from 'node:assert/strict'
import test from 'node:test'
import { nextIncomingSort, sortIncomingEntries } from '../src/utils/incomingEntrySort.js'

const ascending = field => nextIncomingSort(null, field)
const descending = field => nextIncomingSort(ascending(field), field)

test('先对筛选后的全部进账排序，再分页，切换字段从升序开始且不修改原始列表', () => {
  const rows = Object.freeze(Array.from({length:25}, (_, i) => ({amount: String(25-i)})))
  const firstPage = sortIncomingEntries(rows, ascending('amount')).slice(0, 20)
  assert.equal(firstPage[0].amount, '1')
  assert.equal(firstPage.at(-1).amount, '20')
  assert.equal(rows[0].amount, '25')
  assert.deepEqual(nextIncomingSort(descending('amount'), 'payer'), ascending('payer'))
  const reset = nextIncomingSort(descending('amount'), 'amount')
  assert.equal(reset, null)
  assert.equal(sortIncomingEntries(rows, reset), rows)
})

test('收入按数值排序，同值保持原优先级，空值双向置底', () => {
  const rows = [{}, {amount:'＋￥１，２００.００'}, {unverified_amount:'358.00'},
    {possible_income:'357.75'}, {duplicate_payment:{amount:'358'}}, {amount:0}, {ocr_income:'9.90'}]
  assert.deepEqual(sortIncomingEntries(rows, ascending('amount')), [5,6,3,2,4,1,0].map(i => rows[i]))
  assert.deepEqual(sortIncomingEntries(rows, descending('amount')), [1,2,4,3,6,5,0].map(i => rows[i]))
})

test('户名与结算单元各自按自然顺序排列，核对结果按筛选选项顺序排列', () => {
  const states = ['系统已成功核对','人工已核对','未匹配客户']
  const rows = [{payer:'客户2',target:{label:'TP-10'},result:states[1]},
    {payer:'客户10',target:{label:'TP-2'},result:states[0]}, {result:states[2]}]
  assert.deepEqual(sortIncomingEntries(rows, descending('payer')), [rows[1],rows[0],rows[2]])
  assert.deepEqual(sortIncomingEntries(rows, descending('unit')), rows)
  assert.deepEqual(sortIncomingEntries(rows, descending('result'), row => row.result, states), [rows[2],rows[0],rows[1]])
})

test('提取时间比较实际时刻和小数秒，缺少提取时间不使用处理时间替代', () => {
  const rows = [{extracted_at:'2026-12-16T16:00:00.000002Z'}, {extracted_at:'2026-12-17 00:00:00.000001'},
    {processed_at:'2026-12-19T10:00:00+08:00'}, {extracted_at:'2026-12-17T00:01:00+08:00'}]
  assert.deepEqual(sortIncomingEntries(rows, ascending('extracted_at')), [rows[1],rows[0],rows[3],rows[2]])
  assert.deepEqual(sortIncomingEntries(rows, descending('extracted_at')), [rows[3],rows[0],rows[1],rows[2]])
})
