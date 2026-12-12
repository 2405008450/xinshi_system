export function withNewCustomerSupplement(value) {
  const text=String(value||'').trim()
  return /(^|\n)新客户(?:\n|$)/.test(text)?text:'新客户'+(text?'\n'+text:'')
}
