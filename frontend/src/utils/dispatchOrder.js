// 使用实际关联 ID，同一资源可为同一项目日期下的多个订单处理稿件。
export function dispatchSourceOrder(assignment) {
  const rootId = assignment?.translation_project_id
  const id = assignment?.sub_order_id || rootId
  if (!rootId || (assignment.entity_type === 'suborder' && !assignment.sub_order_id)) return null
  return { id, rootId, orderNo: assignment.order_no_snapshot }
}

const reasons = { backfill: '历史编号调整', confirm: '确认安排', reassign: '改派' }

export function dispatchNumberItems(assignment) {
  const record = assignment.number_record
  const fields = [
    ['dispatchOrderNo', '派稿单号', assignment.dispatch_order_no],
    ['dispatchTranslator', '译员', assignment.translator_name_snapshot || assignment.translator_name],
  ]
  if (record) {
    fields.push(
      ['numberReason', '编号记录', reasons[record.reason] || record.reason],
      ['numberRecordedAt', '记录时间', record.recorded_at],
      ['numberAssignedAt', '安排时间', record.assigned_at],
    )
    if (record.reason === 'backfill' && record.previous_order_no) {
      fields.push(['previousOrderNo', '原派稿引用的项目订单号', record.previous_order_no])
    }
  }
  return fields.map(([key, label, value]) => ({ key, label, valueGetter: () => value }))
}

// 与后端 _numbered_mail_body 保持一致。只允许替换独立派稿字段，不在正文中全局替换编号。
const mailLabel = String.raw`((?:派稿|外派)(?:订单号|单号)|订单号)`
const mailValue = String.raw`(RC[0-9]{6,}-TP[0-9]{6}-[0-9]{2,}|TP-(?:20)?[0-9]{6}-[0-9]+(?:\.[0-9]+)*|确认后自动生成|发送时自动补录)`
const inline = String.raw`(?:[ \t]|&nbsp;|\xa0|<\/?(?:b|i|u|strong|em|span|font)\b[^>\n]*>)*`
const mailLine = new RegExp(String.raw`^[ \t]*${mailLabel}[ \t]*[：:][ \t]*${mailValue}(?=[ \t]*\r?$)`, 'gm')
const mailHtml = new RegExp(
  String.raw`(?:^|<(?:p|div|br)\b[^>\n]*>)${inline}${mailLabel}${inline}[：:]${inline}${mailValue}(?=${inline}(?:\r?$|<\/?(?:p|div|br)\b))`, 'gim',
)
const legacyHeader = /^(?:[^\r\n]{0,120}您好[：:！!，,]?\s*)?(?:现安排您处理以下稿件[：:])?$/

export function refreshDispatchMailNumber(body, number, orderNo, html = false) {
  if (!body || !number) return body
  let candidate
  for (const match of body.matchAll(html ? mailHtml : mailLine)) {
    const [, label, old] = match
    if (old.toUpperCase().startsWith('TP-') && old !== orderNo) continue
    if (label !== '订单号') {
      candidate = match
      break
    }
    if (!candidate) {
      let prefix = body.slice(0, match.index)
      if (html) prefix = prefix.replace(/<[^>]*>/g, ' ').replaceAll('&nbsp;', ' ')
      if (legacyHeader.test(prefix.trim())) candidate = match
    }
  }
  if (!candidate) return (html ? `<p>派稿单号：${number}</p>` : `派稿单号：${number}\n`) + body
  const end = candidate.index + candidate[0].length
  return body.slice(0, end - candidate[2].length) + number + body.slice(end)
}

const deliveryLabels = { ready: '待发送', sent: '已发送', failed: '发送失败' }

// 财务接口会递归转为驼峰。只为内部展示生成新对象，避免把派稿信息写入客户单据。
export function financeDispatchOrders(row, visibleOrderIds) {
  const direct = row.dispatchOrders || row.dispatch_orders || []
  const children = row.matchedChildDispatchOrders || row.matched_child_dispatch_orders || []
  const found = new Map()
  for (const line of [...direct, ...children]) {
    const number = line.dispatchOrderNo || line.dispatch_order_no
    if (!number || !deliveryLabels[line.status] || found.has(number)) continue
    const record = line.numberRecord || line.number_record
    const subOrderId = line.subOrderId || line.sub_order_id
    const childMatch = Boolean(subOrderId && subOrderId !== row.id)
    if (childMatch && visibleOrderIds?.has(subOrderId)) continue
    found.set(number, {
      id: line.id,
      dispatch_order_no: number,
      deliveryLabel: deliveryLabels[line.status],
      status: line.status,
      entity_type: line.entityType || line.entity_type,
      translation_project_id: line.translationProjectId || line.translation_project_id,
      sub_order_id: subOrderId,
      order_no_snapshot: line.orderNoSnapshot || line.order_no_snapshot,
      translator_name_snapshot: line.translatorNameSnapshot || line.translator_name_snapshot,
      childMatch,
      number_record: record && {
        reason: record.reason,
        previous_order_no: record.previousOrderNo || record.previous_order_no,
        recorded_at: record.recordedAt || record.recorded_at,
        assigned_at: record.assignedAt || record.assigned_at,
      },
    })
  }
  return [...found.values()]
}
