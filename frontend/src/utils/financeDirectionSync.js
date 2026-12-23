// 仅通知同一登录用户的财务窗口重新读取，不跨窗口传递价格或草稿。
const subscribers = new Set()
let channel
function deliver(change) {
  if (!change?.id || change.owner !== localStorage.getItem('user_id')) return
  for (const fn of subscribers) fn(change)
}
function connect() {
  if (channel || typeof window === 'undefined' || !window.BroadcastChannel) return
  try {
    channel = new window.BroadcastChannel('translation-finance-direction')
    channel.onmessage = ({data}) => deliver(data)
  } catch { /* 浏览器限制跨标签页通信时，仍在保存前校验方向。 */ }
}
export function notifyFinanceDirection(order) {
  if (!order?.id || order.languagePair === undefined) return
  connect()
  const change = {owner:localStorage.getItem('user_id'), id:order.id, languagePair:order.languagePair}
  if (change.owner) channel?.postMessage(change)
  deliver(change)
}
export function onFinanceDirection(handler) {
  connect()
  subscribers.add(handler)
  return () => subscribers.delete(handler)
}
