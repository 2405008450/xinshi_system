const el = id => document.getElementById(id)
const token = location.hash.slice(1)
const states = {
  pending:'请选择支付方式', paid:'支付成功，请勿重复付款', expired:'收款单已过期',
  closed:'收款单已关闭', review:'交易待核实，请联系业务员，勿重复付款',
  refunding:'退款处理中', refunded:'已退款',
  refund_closed:'退款已关闭，请联系业务员', refund_abnormal:'退款异常，请联系业务员'
}
let busy = false
async function request(action, channel) {
  const response = await fetch('/api/pay/public/' + action, {
    method:'POST', headers:{'Content-Type':'application/json'}, credentials:'omit',
    body:JSON.stringify({token, channel}), signal:AbortSignal.timeout(12000)
  })
  if (!response.ok) throw new Error(String(response.status))
  return response.json()
}
async function update(channel) {
  if (busy) return
  busy = true
  el('methods').replaceChildren()
  el('refresh').disabled = true
  try {
    if (channel) {
      el('status').textContent = '正在打开支付页面…'
      const {url,qr} = await request('start', channel)
      if (channel === 'wechat' && qr) {
        el('wechat').src = 'data:image/png;base64,' + qr
        el('scan').hidden = false
        el('status').textContent = '微信扫码支付'
        return
      }
      if (new URL(url).protocol !== 'https:') throw new Error()
      location.assign(url)
      return
    }
    const data = await request('status')
    el('bill').hidden = false
    el('amount').textContent = '¥ ' + (data.cents / 100).toFixed(2)
    el('number').textContent = data.number
    el('stage').textContent = {deposit:'定金', final:'尾款', full:'全款'}[data.stage]
    el('expires').textContent = new Date(data.expires).toLocaleString('zh-CN',{timeZone:'Asia/Hong_Kong',hour12:false}) + ' (UTC+8)'
    el('status').textContent = states[data.status]
    if (data.status === 'pending' && !el('scan').hidden) {
      el('status').textContent = '尚未确认到账，已付款请勿重复支付'
      return
    }
    el('scan').hidden = true
    el('wechat').removeAttribute('src')
    if (data.status !== 'pending') return
    if (!data.channels.length) el('status').textContent = '暂无可用渠道，请联系业务员'
    for (const method of data.channels) {
      const button = document.createElement('button')
      button.textContent = method.label
      button.onclick = () => update(method.key)
      el('methods').append(button)
    }
  } catch (error) {
    el('status').textContent = error.message==='409' ? '暂不能付款，请联系业务员核实订单' :
      ['404','422'].includes(error.message) ? '收款链接无效' : '暂时无法确认付款，请刷新核实'
  } finally {
    busy = false
    el('refresh').disabled = false
  }
}
el('refresh').onclick = () => update()
window.addEventListener('pageshow', () => update())
document.addEventListener('visibilitychange', () => { if (!document.hidden) update() })
