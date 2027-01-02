import { businessDateTimeInputValue } from './dateTime.js'

export const PRICE_NOTICE = '尽量少用固定收费，优先按单价计费，方便客户下次下单时自动匹配单价。学位证等规格固定的证件宜按元/份，一般文件篇幅差异大，宜按元/页或元/字。'

const fallback = new Map()
export const PAYMENT_NOTICE='有付款水单？请先上传截图，系统会自动填写。缺漏项可手动补充，标红的“待复核”项请对照原图检查。'

// 前十个自然日和之后一个月的每周提醒日，按窗口提示。再往后每七天只提示一次。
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
  if (valid) {
    const start=new Date((first+10)*86400000)
    const end=new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth()+2,0))
    end.setUTCDate(Math.min(start.getUTCDate(),end.getUTCDate()))
    if(last===today)return today<end.getTime()/86400000
    if(today>=first+10 && today-Math.max(first+9,last)<7)return false
  }
  const value = [valid ? first : today, today].join(',')
  try { storage.setItem(key,value) } catch { fallback.set(key,value) }
  return true
}
