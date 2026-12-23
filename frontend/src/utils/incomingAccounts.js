export const icbc = 'zzf_icbc'
export const abc = 'zzf_abc'
export const alipay = 'alipay'
export const wechat = 'lulu'
export const shop = 'shop'
export const accountsWithoutPayerName = [icbc, shop]
export const pinganWeb = 'sz_pa_web'
export const bocAccounts = { zzf_boc: '赵震锋中行', ljq_boc: 'LUU中行' }
export const cmbAccounts = { zzf_cmb: '赵震锋招行', ljq_cmb: 'LUU招行' }
export const singleReceiptAccounts = [icbc, abc, shop, ...Object.keys(bocAccounts)]
export const personalAccounts = [...singleReceiptAccounts, ...Object.keys(cmbAccounts), alipay, wechat]
export const automaticAccounts = ['gz_gf', 'sh_gf', pinganWeb, 'sz_pa_mobile', ...personalAccounts]
export const reviewVersion = row => [row.edited_at || '', row.reviewed_at || ''].sort().pop()

export function receiptDetails(row) {
  const details = []
  const seen = new Set()
  const add = (label, raw) => {
    const value = String(raw ?? '').trim()
    const key = label + '\n' + value
    if (!label || !value || /^[-—–/·]+$/.test(value) || seen.has(key)) return
    seen.add(key)
    details.push({ label, value })
  }
  for (const item of row.transaction_fields || []) add(item.label, item.value)
  if (!row.transaction_fields) {
    for (const line of (row.transaction_accounts || '').split('\n')) {
      const colon = line.indexOf('：')
      if (colon > 0) add(line.slice(0, colon), line.slice(colon + 1))
    }
  }
  const compact = value => String(value || '').replace(/\s/g, '')
  if (row.counterparty && !details.some(item => /对方|对手/.test(item.label)
      && compact(item.value) === compact(row.counterparty))) {
    add(row.account === abc ? '对方账户' : '对方账号', row.counterparty)
  }
  for (const item of row.transaction_remark_items || []) add(item.label, item.value)
  if (!row.transaction_remark_items?.length) add('备注', row.transaction_remark)
  return details
}
