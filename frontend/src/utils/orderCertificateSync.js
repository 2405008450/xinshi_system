import { savedCertificate, sameCertificate } from './translationCertificate.js'
import { financePageSplit } from './financePageSplit.js'

// 只传已保存的证件分类、待核实原因和流水版本。按订单 UUID 同步。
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
    certificate:savedCertificate({...row.certificate, category}),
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
  const split = financePageSplit(row)
  const grouped = ['source', 'child'].includes(split?.role) && 'certificate' in split
  // 拆页后只接受当前组内的核实与选版，拒绝迟到的整份文件分类。
  if (grouped && (split.certificate?.category ?? null) !== category) return
  row.certificate = savedCertificate({...change.certificate, category})
  row.certificateCategory = category
  if (grouped) split.certificate = row.certificate
  if (change.projectFileId !== undefined) row.projectFileId = change.projectFileId
}

// 整单编辑时，仅提交用户实际改动的分类，避免同时打开的旧表单覆盖其它页面的更新。
export function certificateDraft() {
  let original = null
  return {
    reset(row) { original = savedCertificate(row.certificate) },
    receive(form, change) {
      if (form.id !== change.id) return
      if (sameCertificate(form.certificate, original)) applyOrderCertificate(form, change)
      original = change.certificate
    },
    omitUnchanged(payload) {
      if (sameCertificate(payload.certificate, original)) delete payload.certificate
    },
    // 子单和财务分两步保存。子单保存成功即完成本次核实，后续财务重试不重复提交。
    acceptSaved(form, payload, saved) {
      if (payload.certificate === undefined) return
      original = savedCertificate(saved?.certificate === undefined ? payload.certificate : saved.certificate)
      if (sameCertificate(form.certificate, payload.certificate)) form.certificate = savedCertificate(original)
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
