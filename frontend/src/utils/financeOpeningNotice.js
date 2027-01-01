import { businessDateTimeInputValue } from './dateTime.js'

export const PRICE_NOTICE = '尽量少用固定收费，优先按单价计费，方便客户下次下单时自动匹配单价。学位证等规格固定的证件宜按元/份，一般文件篇幅差异大，宜按元/页或元/字。'

const fallback = new Map()

// 同一提醒日每次打开均提示。错过每周提醒时，顺延到实际打开的那天。
export function noticeDue(kind, now = new Date(), storage) {
  const today = Date.parse(businessDateTimeInputValue(now).slice(0,10)+'T00:00:00Z') / 86400000
  if (!Number.isFinite(today)) return false
  let owner = ''
  try {
    storage ??= globalThis.localStorage
    owner = storage?.getItem('user_id') || storage?.getItem('user_name') || ''
  } catch { storage = null }
  const key = 'finance:opening-notice:v1:' + kind + ':' + owner
  let raw = fallback.get(key)
  try { raw ??= storage?.getItem(key) } catch { storage = null }
  const [first,last] = String(raw || '').split(',').map(Number)
  const valid = Number.isInteger(first) && first > 0 && Number.isInteger(last) && first <= last && last <= today
  if (valid && last === today) return true
  if (valid && (kind !== 'price' || today >= first + 10)) {
    const previous = kind === 'price' ? Math.max(first + 9, last) : last
    if (today - previous < 7) return false
  }
  const value = [valid ? first : today, today].join(',')
  try { storage.setItem(key,value) } catch { fallback.set(key,value) }
  return true
}
