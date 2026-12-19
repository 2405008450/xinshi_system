import { icbc, shop } from './incomingAccounts.js'
import { recognitionIssue } from './incomingHistory.js'

const hasPayerLabel = text => /^客户名[：:]/.test(text)

// 核对记录可能来自历史批次。付款登记和人工选单中的客户不能证明原图户名命中。
export function incomingPayerSummary(row) {
  const first = Array.isArray(row.match_details) ? row.match_details[0] : null
  if (typeof first === 'string' && hasPayerLabel(first.trim())) return first.trim()
  if (row.payer_review) return '客户名：识别待核实'
  if (row.sub_client_review) return '客户名：二级子客户待核实'
  if (row.mask_priority) return '客户名：星号遮挡待核实'
  if (!row.payer?.trim()) return [icbc, shop].includes(row.account) ? '客户名：未提供' : '客户名：未识别'
  if (row.reason?.includes('同名客户')) return '客户名：同名待核实'
  if (row.similar?.length) return '客户名：近似待核实'
  if (row.amount_only || row.reason?.includes('系统中无法查到该客户')) return '客户名：未匹配'
  if (row.registered_link || row.reviewer || row.match_origin === 'manual' || row.match_name ||
      row.removed_target || row.excluded || row.manual_input) return '客户名：无核对记录'
  if (row.matched_client || row.no_projects) return '客户名：已匹配'
  return row.matched_client === false ? '客户名：未匹配' : '客户名：无核对记录'
}

// 老批次把付款方式缺失、币种不符合并成同一句。没有核对步骤时不推断具体原因。
export function incomingReason(row) {
  const reason = row.reason || ''
  if(reason==='店铺公司微信交易时间缺失、无效或晚于当前时间，需人工核实'&&!row.at){
    return '店铺公司微信交易时间未通过校验，请对照原图核实日期和时分秒'
  }
  const legacy = /^未找到(.+) (USD|EUR|CNY) 付款登记$/.exec(reason)
  if (!legacy) return reason
  const [, method, code] = legacy
  const currency = {USD:'美元', EUR:'欧元', CNY:'人民币'}[code]
  const mismatch = Array.isArray(row.match_details) && row.match_details.some(line =>
    typeof line === 'string' && line.includes('币种均与进账币种'))
  const finding = mismatch ? '找到了该付款方式的实收登记，但币种均与本笔进账不符' : '未找到同时符合该付款方式和币种的可核对实收登记'
  return `本笔进账对应「${method}」，币种为${currency}（${code}）。${finding}。请到项目「价格与付款」核实实收登记的付款方式和币种。`
}

// 展开时保留原有红色提示，同一说明只显示一次。
export function incomingMatchWarnings(row) {
  const issue = recognitionIssue(row)
  return [...new Set([issue === row.reason ? '' : issue, incomingReason(row), row.difference_reason]
    .filter(value => value && value !== '已系统自动匹配但存疑'))]
}

export function incomingMatchSteps(row) {
  if (!Array.isArray(row.match_details)) return []
  const hidden = new Set([incomingPayerSummary(row), row.reason, ...incomingMatchWarnings(row)])
  const steps = row.match_details.filter(line => typeof line === 'string').map(line => line.trim())
  return [...new Set(steps.filter(line => line && !hidden.has(line)))]
}
