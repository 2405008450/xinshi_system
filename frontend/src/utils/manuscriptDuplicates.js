// 同一个项目下母单、子单、兄弟子单都可以分别派给同一译员。文件名和订单号不参与辨认。
function sameOrder(order, batch) {
  if (!order?.translation_project_id || order.translation_project_id !== batch.translation_project_id) return false
  if (order.entity_type !== batch.entity_type) return false
  if (order.entity_type === 'suborder') {
    return Boolean(order.sub_order_id) && order.sub_order_id === batch.sub_order_id
  }
  return order.entity_type === 'project' && !order.sub_order_id && !batch.sub_order_id
}

export function existingDispatches(order, translatorIds, batches, confirmedNumber = '') {
  const selected = new Set(translatorIds.filter(Boolean))
  const matches = []
  for (const batch of batches) {
    if (!sameOrder(order, batch) || !['ready', 'partially_sent', 'sent'].includes(batch.status)) continue
    for (const line of batch.arrangements || []) {
      if (!['ready', 'failed', 'sent'].includes(line.status) || line.reassigned_to_arrangement_id) continue
      // 后端按资源主档核对。同一资源有不同译员档案时，以后端明确返回的单号定位。
      if (confirmedNumber ? line.dispatch_order_no === confirmedNumber : selected.has(line.translator_id)) {
        matches.push({ batch, line })
      }
    }
  }
  return matches
}

export function conflictNumber(detail) {
  return typeof detail === 'string' && detail.includes('勿重复派稿')
    ? detail.match(/安排派稿\s+(RC\d+-TP\d{6}-\d+)（/)?.[1] || ''
    : ''
}
