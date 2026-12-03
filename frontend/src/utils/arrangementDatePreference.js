import { dateText } from './resourceDevelopment.js'

export const arrangementDateChoices = [{value:-1,label:'昨天'},{value:0,label:'今天'},{value:1,label:'明天'}]
export const arrangementDatePreferenceKey = user => `resource-development:arrangement-default-day:${encodeURIComponent(user || 'anonymous')}`
export function readArrangementDateOffset(storage,user) {
  try { const raw=storage.getItem(arrangementDatePreferenceKey(user));const value=JSON.parse(raw);return raw!==null&&[-1,0,1].includes(value)?value:1 } catch { return 1 }
}
export function arrangementDefaultDate(offset,now=new Date()) {
  // 先取 UTC+8 业务日期，再以 UTC 日历偏移，避免浏览器时区和夏令时干扰。
  const today=dateText(now),day=new Date(`${today}T00:00:00Z`)
  day.setUTCDate(day.getUTCDate()+([-1,0,1].includes(offset)?offset:1))
  return day.toISOString().slice(0,10)
}
