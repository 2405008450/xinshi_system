// 草稿本体仍由各项目的草稿机制保存；此处仅把对应窗口的记录带入创建事务。
const models = new Map()
export const projectDateAdjustmentPayload = changes => changes.map(({from_date,to_date,reason,adjustment_type,previous_order_no,order_no}) => ({from_date,to_date,reason,...(adjustment_type==='sequence'?{adjustment_type,previous_order_no,order_no}:{})}))
export function registerProjectDateDraft(kind, model) {
  const entry = { owner: localStorage.getItem('user_id'), model }
  if (!models.has(kind)) models.set(kind, new Set())
  models.get(kind).add(entry)
  return () => models.get(kind)?.delete(entry)
}
export function projectDateDraftHeaders(config) {
  if (String(config.method).toLowerCase() !== 'post') return
  const kind = String(config.url).match(/^\/projects\/(translation|interpretation|annotation|recruitment)\/?$/)?.[1]
  if (!kind) return
  const number = config.data?.project_date_window_order_no || config.data?.order_no || config.data?.orderNo
  const candidates = [...(models.get(kind) || [])].filter(entry => entry.owner === localStorage.getItem('user_id') && !entry.model.id && (!number || entry.model.orderNo === number))
  if (candidates.length !== 1) return
  const changes = candidates[0].model.projectDateAdjustments || []
  if (changes.length) config.headers['X-Project-Date-Adjustments'] = encodeURIComponent(JSON.stringify(projectDateAdjustmentPayload(changes)))
}
