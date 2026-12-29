import assert from 'node:assert/strict'
import test from 'node:test'
import {
  combinedInvoiceTotal, compatibleInvoice, invoiceRef, invoiceRows, loadInvoiceUnits, mergeSavedInvoices,
} from '../src/utils/multiInvoice.js'

const types = ['translation', 'interpretation', 'annotation', 'recruitment', 'development']
function sample(module, amount = '0.10', currency = 'CNY', client = 'parent') {
  return {
    module, id: 'statement:1', client_id: client, invoice_version: 'a'.repeat(64),
    invoice_request_records: [{ id: 'old' }],
    ledger_amounts: { [currency]: amount },
    audit_projects: [{ id: module, client_id: client, sub_client_id: 'sub-' + module }],
  }
}

test('多类发票查询沿用同一组经理和排除客户条件，单类入口只查询本类', async () => {
  const calls = []
  const options = { params: { only_mine: true, excluded_customers: 'sub:example' }, signal: new AbortController().signal }
  const api = { get: async (url, request) => {
    assert.equal(request, options)
    calls.push(url)
    return { items: [sample(url.split('/').at(-1))] }
  } }
  const units = await loadInvoiceUnits(api, 'multi', options)
  assert.deepEqual(units.map(row => row.module), types)
  assert.deepEqual(calls, types.map(type => '/invoice-parties/settlement-units/' + type))
  const rows = invoiceRows(units, 'multi')
  assert.equal(new Set(rows.map(row => row.id)).size, types.length)
  assert.equal(invoiceRef(rows[0], true).unit_id, 'statement:1')
  assert.equal(invoiceRef(rows[0], true).module, rows[0].module)
  calls.length = 0
  const [original] = invoiceRows(await loadInvoiceUnits(api, 'translation', options), 'translation')
  assert.equal(original.id, 'statement:1')
  assert.ok(!('module' in invoiceRef(original)))
  assert.equal(calls.length, 1)
})

test('同一母客户不同子客户可合开，混币、跨客户、金额不全不能合开', () => {
  const one = unit => invoiceRows([unit], 'multi')[0]
  const first = one(sample('translation', '0.10'))
  const other = one(sample('recruitment', '0.20'))
  assert.equal(compatibleInvoice(other, first), true)
  assert.deepEqual(combinedInvoiceTotal([first, other]), { CNY: '0.30' })
  for (const item of [
    sample('annotation', '0.20', 'USD'), sample('translation', '10', 'CNY', 'other'),
    { ...sample('interpretation'), ledger_pending: true }, { ...sample('annotation'), ledger_amounts: {} },
    { ...sample('annotation'), ledger_amounts: { CNY: '10', USD: '1' } },
  ]) {
    assert.equal(compatibleInvoice(one(item), first), false)
    assert.deepEqual(combinedInvoiceTotal([first, one(item)]), {})
  }
})

test('合开保存只更新所选项目类型和单元，原需求记录保留', () => {
  const units = types.map(type => sample(type))
  const saved = units.slice(1, 3).map(unit => ({ module: unit.module, id: unit.id, invoice_version: 'new' }))
  const updated = mergeSavedInvoices(units, saved)
  assert.equal(updated[0], units[0])
  assert.equal(updated[3], units[3])
  assert.equal(updated[1].invoice_version, 'new')
  assert.equal(updated[2].invoice_version, 'new')
  assert.deepEqual(updated[2].invoice_request_records, [{ id: 'old' }])
})


test('分批加载保留筛选条件，失效的快照整体替换', async () => {
  const offsets = [], sizes = []
  const api = { get: async (_, { params }) => {
    offsets.push(params.offset)
    assert.equal(params.view, 'list')
    assert.equal(params.only_mine, true)
    if (!params.cursor) return { items: [{ id: 'old' }], cursor: 'a' }
    if (params.offset === 1) return { items: [{ id: 'next' }], cursor: 'a', offset: 1 }
    return { items: [{ id: 'new' }], offset: 0 }
  } }
  const rows = await loadInvoiceUnits(api, 'translation', { params: { only_mine: true } }, items => sizes.push(items.length))
  assert.deepEqual(offsets, [0, 1, 2])
  assert.deepEqual(sizes, [1, 1])
  assert.deepEqual(rows, [{ id: 'new', module: 'translation' }])
})
