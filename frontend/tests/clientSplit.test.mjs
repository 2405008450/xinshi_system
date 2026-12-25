import test from 'node:test'
import assert from 'node:assert/strict'
import {
  assignSplitItem, copySplitNames, isChangedName, partitionSplitItems, splitColumns, splitGroups,
  nextSplitChoice, restoreSplitAssignments, splitItemStamp,
} from '../src/utils/clientSplit.js'

test('拆分时仅复制名称，不复制原编号或添加分配数字', () => {
  const source = { client_code: 'A-1', client_name: '甲有限公司', client_short_name: '甲', english_name: 'A Ltd.' }
  const names = copySplitNames(source)
  assert.deepEqual(names, {
    client_name: '甲有限公司', client_short_name: '甲', english_name: 'A Ltd.', english_short_name: '',
  })
  names.client_short_name = '乙'
  assert.equal(source.client_short_name, '甲')
  assert.equal(isChangedName(names.client_short_name, source.client_short_name), true)
  assert.equal(isChangedName(names.client_name, source.client_name), false)
  assert.equal(isChangedName('  ', source.client_name), false)
  assert.equal(isChangedName('  Ab C ', 'ABC'), false)
})

test('双选会进入两份预览，拖至已选侧不撤销，联系人始终改派', () => {
  const project = { key: 'p', share_mode: 'reference' }
  const field = { key: 'f', share_mode: 'copy' }
  const contact = { key: 'c', share_mode: 'single' }
  for (const item of [project, field]) {
    assert.equal(nextSplitChoice(item, 1, 2), 'both')
    assert.equal(nextSplitChoice(item, 2, 1, true), 'both')
    assert.equal(nextSplitChoice(item, 'both', 1), 2)
    assert.equal(nextSplitChoice(item, 'both', 2, true), 'both')
  }
  assert.equal(nextSplitChoice(contact, 1, 2), 2)
  assert.equal(nextSplitChoice(contact, 2, 1, true), 1)
  assert.deepEqual(partitionSplitItems([project, field, contact], { p: 'both', f: 'both', c: 1 }), {
    original: [project, field, contact], created: [project, field], pending: [], complete: true,
  })
})

test('草稿只恢复当前权限下未变化的资料，联动项变化时需重新分配整组', () => {
  const rows = [
    { key: 'p', value: '订单1', share_mode: 'reference' },
    { key: 'a', value: '甲', group: 'g' }, { key: 'b', value: '乙', group: 'g' },
    { key: 'f', value: '广州', share_mode: 'copy' }, { key: 'c', share_mode: 'single' },
    { key: 'r', original_only: true, share_mode: 'single' },
  ]
  const saved = Object.fromEntries(rows.map(r => [r.key, [r.group || r.original_only ? 2 : 'both', splitItemStamp(r)]]))
  assert.deepEqual(restoreSplitAssignments(rows, saved), { p: 'both', a: 2, b: 2, f: 'both' })
  rows[0].share_mode = 'single'
  rows[2].value = '丙'
  assert.deepEqual(restoreSplitAssignments(rows, saved), { f: 'both' })
})

test('资料平均分列，顺序、数量和归属相互独立', () => {
  for (const count of [0, 1, 2, 5, 100]) {
    const items = Array.from({ length: count }, (_, key) => ({ key }))
    const [left, right] = splitColumns(items)
    assert.ok(Math.abs(left.length - right.length) <= 1)
    assert.deepEqual([...left, ...right], items)
  }
})

test('同一组的资料跨列联动，可改派、撤销，未分组的资料始终独立', () => {
  const items = [{ key: 'a', group: 'g' }, { key: 'b' }, { key: 'c', group: '' }, { key: 'd', group: 'g' }]
  const groups = splitGroups(items)
  const assignments = {}
  assignSplitItem(assignments, groups, items[0], 1)
  assignSplitItem(assignments, groups, items[1], 2)
  assert.deepEqual(assignments, { a: 1, d: 1, b: 2 })
  assignSplitItem(assignments, groups, items[3], 2)
  assert.deepEqual(assignments, { a: 2, d: 2, b: 2 })
  assignSplitItem(assignments, groups, items[0], null)
  assert.deepEqual(assignments, { b: 2 })
})

test('必须全部分配且新客户至少一项，原客户可不留资料，预览保持原始顺序', () => {
  const items = [{ key: 'a' }, { key: 'b' }]
  assert.equal(partitionSplitItems([], {}).complete, false)
  assert.equal(partitionSplitItems(items, { a: 1, b: 1 }).complete, false)
  assert.equal(partitionSplitItems(items, { b: 2 }).complete, false)
  assert.deepEqual(partitionSplitItems(items, { b: 2, a: 2 }), {
    original: [], created: items, pending: [], complete: true,
  })
  assert.deepEqual(partitionSplitItems(items, { b: 1, a: 2 }), {
    original: [items[1]], created: [items[0]], pending: [], complete: true,
  })
})
