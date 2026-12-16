import test from 'node:test'
import assert from 'node:assert/strict'
import { conflictNumber, existingDispatches } from '../src/utils/manuscriptDuplicates.js'

const order = { translation_project_id: 'p', sub_order_id: 'sub1', entity_type: 'suborder' }
const batch = {
  ...order, id: 'b', status: 'partially_sent', order_no_snapshot: 'TP-260930-018.001',
  arrangements: ['ready', 'sent', 'failed', 'cancelled', 'draft'].map((status, i) => ({
    id: String(i), status, translator_id: 't' + i, dispatch_order_no: `RC00018${i}-TP260930-01`,
  })),
}

test('同一订单只提示已确认的有效译员，失败和待发送沿用原派稿', () => {
  const selected = batch.arrangements.map(line => line.translator_id)
  const hits = existingDispatches(order, selected, [batch])
  assert.deepEqual(hits.map(hit => hit.line.status), ['ready', 'sent', 'failed'])
  assert.equal(hits[0].batch, batch)
  assert.equal(hits[1].line, batch.arrangements[1])
  for (const status of ['draft', 'cancelled']) {
    assert.deepEqual(existingDispatches(order, selected, [{ ...batch, status }]), [])
  }
})

test('同一译员的其他母单、子单、兄弟订单及未知子单互不干扰，同单仍可派其他译员', () => {
  const root = { translation_project_id: 'p', entity_type: 'project', sub_order_id: null }
  const parentBatch = { ...batch, ...root }
  for (const other of [
    root, { ...order, translation_project_id: 'other' }, { ...order, sub_order_id: 'sub2' },
    { ...order, sub_order_id: null }, { ...order, entity_type: 'project' },
  ]) {
    assert.deepEqual(existingDispatches(other, ['t0'], [batch]), [])
  }
  assert.deepEqual(existingDispatches(order, ['t0'], [parentBatch]), [])
  assert.equal(existingDispatches(root, ['t0'], [parentBatch]).length, 1)
  assert.deepEqual(existingDispatches(order, ['new'], [batch]), [])
})

test('历史多批都可打开，输入不被更改', () => {
  const next = { ...batch, id: 'b2', status: 'sent', arrangements: [
    { ...batch.arrangements[0], id: 'later', status: 'sent', dispatch_order_no: 'RC000180-TP260930-02' },
  ] }
  const before = JSON.stringify([batch, next])
  const hits = existingDispatches(order, ['t0'], [batch, next])
  assert.deepEqual(hits.map(hit => hit.line.dispatch_order_no), ['RC000180-TP260930-01', 'RC000180-TP260930-02'])
  assert.equal(JSON.stringify([batch, next]), before)
})

test('分页外同人不同档案仅依据后端明确返回的派稿单号和母子订单 ID 继续办理', () => {
  const number = conflictNumber('该订单已为测试安排派稿 RC000180-TP260930-01（待发送）。请在稿件安排记录中打开原单，勿重复派稿。')
  assert.equal(number, batch.arrangements[0].dispatch_order_no)
  assert.equal(conflictNumber('错误 RC000180-TP260930-01'), '')
  assert.equal(conflictNumber('原项目 TP-260930-018.001'), '')
  assert.equal(existingDispatches(order, [], [batch], number)[0].line.id, '0')
  assert.deepEqual(existingDispatches(order, [], [{ ...batch, sub_order_id: 'sibling' }], number), [])
})
