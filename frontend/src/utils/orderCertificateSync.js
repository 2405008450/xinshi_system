import { certificateSelection } from './translationCertificate.js'

// 只传已保存的证件分类和流水版本。按订单 UUID 同步，绝不按项目名称或表格行号匹配。
const subscribers = new Set()
let channel
const owner = () => localStorage.getItem('user_id') || ''
function deliver(change) {
  for (const handler of subscribers) {
    try { handler(change) } catch (error) { console.error('文件类型二级同步失败', error) }
  }
}
function connect() {
  if (channel || typeof window === 'undefined' || typeof window.BroadcastChannel !== 'function') return
  try { channel = new window.BroadcastChannel('translation-order-certificate') } catch { return }
  channel.onmessage = ({data}) => {
    if (data?.owner && data.owner === owner() && data.change?.id) deliver(data.change)
  }
}

export function onOrderCertificateSaved(handler) {
  connect()
  subscribers.add(handler)
  return () => subscribers.delete(handler)
}

export function notifyOrderCertificateSaved(row) {
  if (!row?.id) return
  const category = row.certificate === undefined ? row.certificateCategory : row.certificate?.category
  const change = {
    id:row.id, rootId:row.rootId || row.parentProjectId,
    certificate:certificateSelection({...row.certificate, category}),
    certificateCategory:category || null,
    projectFileId:row.projectFileId,
  }
  connect()
  deliver(change)
  channel?.postMessage({owner:owner(), change})
}

export function applyOrderCertificate(row, change) {
  if (!row || row.id !== change.id) return
  const category = change.certificateCategory ?? change.certificate?.category ?? null
  row.certificate = certificateSelection({...change.certificate, category})
  row.certificateCategory = category
  if (change.projectFileId !== undefined) row.projectFileId = change.projectFileId
}

function sameCertificate(left, right) {
  return (left?.category || null) === (right?.category || null) && !!left?.review === !!right?.review
    && (left?.variant || null) === (right?.variant || null)
}

// 整单编辑时，仅提交用户实际改动的分类，避免同时打开的旧表单覆盖其它页面的更新。
export function certificateDraft() {
  let original = null
  return {
    reset(row) { original = row.certificate ? {...row.certificate} : null },
    receive(form, change) {
      if (form.id !== change.id) return
      if (sameCertificate(form.certificate, original)) applyOrderCertificate(form, change)
      original = change.certificate
    },
    omitUnchanged(payload) {
      if (sameCertificate(payload.certificate, original)) delete payload.certificate
    },
  }
}

// 若列表请求发出后另一个窗口完成保存，用最新分类修正较早发出的响应。
export async function readCertificateRows(load) {
  const changes = new Map()
  const stop = onOrderCertificateSaved(change => changes.set(change.id, change))
  try {
    const result = await load()
    if (changes.size) {
      const stack = [...(Array.isArray(result) ? result : result?.items || [])]
      while (stack.length) {
        const row = stack.pop()
        if (changes.has(row.id)) applyOrderCertificate(row, changes.get(row.id))
        if (row.children) stack.push(...row.children)
      }
    }
    return result
  } finally {
    stop()
  }
}
