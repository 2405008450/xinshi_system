import assert from 'node:assert/strict'
import test from 'node:test'
import { dispatchNumberItems, dispatchSourceOrder, financeDispatchOrders, refreshDispatchMailNumber } from '../src/utils/dispatchOrder.js'
import { normalizeTranslatorAssignmentDetails, buildTranslatorAssignmentDetailUpdates } from '../src/utils/translatorAssignmentDetails.js'
import { formatAssignedTranslators } from '../src/utils/translationProjectDetail.js'
import { formatBusinessDateTime } from '../src/utils/dateTime.js'

const assignment = {
  translation_project_id: 'parent',
  order_no_snapshot: 'TP-261215-018.002',
  sub_order_id: 'file',
  entity_type: 'suborder',
  dispatch_order_no: 'RC001234-TP261215-01',
  translator_name_snapshot: '测试译员',
}

test('派稿单号按关联 ID 打开母单或子订单，缺少子订单时不误开母单', () => {
  assert.deepEqual(dispatchSourceOrder(assignment), { id: 'file', rootId: 'parent', orderNo: 'TP-261215-018.002' })
  const source = { ...assignment, sub_order_id: null }
  assert.equal(dispatchSourceOrder(source), null)
  assert.equal(dispatchSourceOrder(null), null)
  const parent = { ...source, entity_type: 'project', order_no_snapshot: 'TP-261215-018' }
  assert.deepEqual(dispatchSourceOrder(parent), { id: 'parent', rootId: 'parent', orderNo: parent.order_no_snapshot })
})

test('历史补录将项目订单号标为原派稿引用，改派不将项目号误报为历史派稿号', () => {
  const number_record = {
    reason: 'backfill',
    previous_order_no: assignment.order_no_snapshot,
    recorded_at: '2026-12-16T16:30:00Z',
    assigned_at: '2026-12-16T09:15:00+08:00',
  }
  const fields = () => Object.fromEntries(dispatchNumberItems({ ...assignment, number_record }).map(item => [item.key, item.valueGetter()]))
  const values = fields()
  const items = dispatchNumberItems({ ...assignment, number_record })
  assert.equal(items.find(item => item.key === 'previousOrderNo').label, '原派稿引用的项目订单号')
  assert.equal(items.find(item => item.key === 'dispatchOrderNo').label, '派稿单号')
  assert.equal(values.previousOrderNo, assignment.order_no_snapshot)
  assert.equal(values.dispatchOrderNo, assignment.dispatch_order_no)
  assert.equal(values.numberReason, '历史编号调整')
  assert.equal(formatBusinessDateTime(values.numberRecordedAt), '2026/12/17 00:30:00')
  assert.equal(formatBusinessDateTime(values.numberAssignedAt), '2026/12/16 09:15:00')
  number_record.reason = 'reassign'
  assert.equal(fields().numberReason, '改派')
  assert.equal(fields().previousOrderNo, undefined)
})

test('历史邮件草稿只更新订单号行，保留项目名、正文和 HTML 标签', () => {
  const before = '张老师您好\r\n订单号：TP-261215-018.002\r\n项目名称：TP-261215-018.002.pdf'
  const expected = '张老师您好\r\n订单号：RC001234-TP261215-01\r\n项目名称：TP-261215-018.002.pdf'
  assert.equal(refreshDispatchMailNumber(before, assignment.dispatch_order_no, assignment.order_no_snapshot), expected)
  const html = '<p>派稿订单号：<b>RC009876-TP261215-03</b></p><p>原项目订单号：TP-261215-018</p>'
  assert.equal(refreshDispatchMailNumber(html, assignment.dispatch_order_no, assignment.order_no_snapshot, true), html.replace('RC009876-TP261215-03', assignment.dispatch_order_no))
  assert.equal(refreshDispatchMailNumber('订单号：确认后自动生成', assignment.dispatch_order_no), '订单号：RC001234-TP261215-01')
  assert.equal(refreshDispatchMailNumber(before, null), before)
})

test('邮件历史模板须匹配原项目，且每封只替换一个可确认的派稿字段', () => {
  const source = assignment.order_no_snapshot
  const number = assignment.dispatch_order_no
  const restore = (body, html = false) => refreshDispatchMailNumber(body, number, source, html)
  const header = '老师您好：\r\n\r\n现安排您处理以下稿件：\r\n'
  const detail = '\r\n订单号：' + source + '\r\n文件名：' + source + '.zip\r\n订单号：ABC'
  const expected = header + '订单号：' + number + detail
  assert.equal(restore(header + '订单号：' + source + detail), expected)
  assert.equal(restore(expected), expected)
  const html = '<p>订单号：' + source + '</p><p><b>派稿单号：</b><span>确认后自动生成</span></p><p>客户单号：ABC</p>'
  assert.equal(restore(html, true), html.replace('确认后自动生成', number))
  for (const body of ['订单号：ABC', '订单号：TP-260930-018', '订单号：' + source + '.zip', '附件名：' + number + '.zip', '其他说明\n订单号：' + source]) {
    assert.equal(restore(body), '派稿单号：' + number + '\n' + body)
  }
})

test('同一译员多批派稿逐条回显，结算提交仍按明细 ID 定位且不允许修改编号', () => {
  const rows = [
    { arrangement_id: 'one', translator_name: '张', dispatch_order_no: 'RC000123-TP261216-01' },
    { arrangementId: 'two', translatorName: '张', dispatchOrderNo: 'RC000123-TP261216-02' },
  ]
  const details = normalizeTranslatorAssignmentDetails(rows)
  assert.deepEqual(details.map(item => item.dispatchOrderNo), ['RC000123-TP261216-01', 'RC000123-TP261216-02'])
  assert.equal(formatAssignedTranslators(rows), '张 · RC000123-TP261216-01、张 · RC000123-TP261216-02')
  const updates = buildTranslatorAssignmentDetailUpdates(details)
  assert.deepEqual(updates.map(item => item.arrangementId), ['one', 'two'])
  assert.ok(updates.every(item => !('dispatchOrderNo' in item) && !('dispatch_order_no' in item)))
})

test('财务同一子订单中的派稿单号和状态分开显示，未派、草稿和已取消记录不产生空行', () => {
  const row = {
    id: 'file',
    orderNo: 'TP-260930-018.001',
    projectName: 'TP-260930-018_外派专检.zip',
    dispatchOrders: ['ready', 'sent', 'failed', 'draft', 'cancelled'].map((status, i) => ({
      id: String(i), status, dispatchOrderNo: `RC00000${i}-TP260930-01`,
      translationProjectId: 'project', subOrderId: 'file', entityType: 'suborder',
      orderNoSnapshot: 'TP-260930-018.001', translatorNameSnapshot: '测试' + i,
      numberRecord: { previousOrderNo: 'TP-260930-018.001', reason: 'backfill', assignedAt: '2026-09-30T09:00:00+08:00' },
    })),
  }
  const before = JSON.stringify(row)
  const lines = financeDispatchOrders(row)
  assert.equal(JSON.stringify(row), before)
  assert.deepEqual(lines.map(item => item.deliveryLabel), ['待发送', '已发送', '发送失败'])
  assert.deepEqual(lines.map(item => item.dispatch_order_no), row.dispatchOrders.slice(0, 3).map(item => item.dispatchOrderNo))
  assert.deepEqual(dispatchSourceOrder(lines[0]), { id: 'file', rootId: 'project', orderNo: row.orderNo })
  assert.equal(lines[0].childMatch, false)
  assert.equal(lines[0].number_record.previous_order_no, row.orderNo)
  assert.equal(lines[0].translator_name_snapshot, '测试0')
  assert.deepEqual(financeDispatchOrders({}), [])
  assert.deepEqual(financeDispatchOrders({ dispatchOrders: [{ status: 'ready', dispatchOrderNo: '' }] }), [])
})

test('折叠母订单只标记下级匹配的派稿，点击仍指向该子订单，兼容下划线字段', () => {
  const match = { ...assignment, status: 'sent' }
  const row = { id: 'parent', orderNo: 'TP-261215-018', matched_child_dispatch_orders: [match] }
  const [line] = financeDispatchOrders(row)
  assert.equal(line.childMatch, true)
  assert.equal(dispatchSourceOrder(line).id, 'file')
  assert.equal(line.order_no_snapshot, 'TP-261215-018.002')
  assert.equal(row.orderNo, 'TP-261215-018')
  assert.equal(financeDispatchOrders({ ...row, dispatch_orders: [match] }).length, 1)
  assert.deepEqual(financeDispatchOrders(row, new Set(['parent', 'file'])), [])
  assert.equal(financeDispatchOrders(row, new Map([['parent', 1]])).length, 1)
})
