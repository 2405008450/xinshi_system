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

import { accountChecks } from './incomingAccountChecks.js'

// 只归类实际核对过程，不能用当前规则倒推旧流水已经执行了哪些检查。
export function incomingBreakdown(row, transactionTime = '') {
  const names = incomingPayerSummary(row).replace(/^客户名[：:]/,'')
  const groups = new Map([['金额',[]],['客户名',[{text:names}]],['日期',[]]])
  const add = (label,text,warning=false) => {
    if (!groups.has(label)) groups.set(label,[])
    const items = groups.get(label)
    if (!items.some(i=>i.text===text)) items.push({text,warning})
  }
  const warnings = incomingMatchWarnings(row)
  const lines = [...incomingMatchSteps(row),...warnings]
  const evidence = [names,...lines].join('\n')
  for (const line of lines) {
    const warning = warnings.includes(line) || line.includes('金额一致，客户名称未匹配')
    const count = /^付款登记：(.+) 共 (\d+) 条，其中同额 (\d+) 条/.exec(line)
    if (count) {
      add('金额','付款登记同额 '+count[3]+' 条')
      add('付款登记',count[1]+' 共 '+count[2]+' 条')
      continue
    }
    const label = /未找到长度及可见字符|未取得对方户名|微信户名不完整|流水未提供可核对的对方户名/.test(line) ? '客户名'
      : /^(付款计划|分期计划)/.test(line) ? '付款计划'
      : /^(交易时间：|交易日|原登记付款日期|同额登记中)|日期缺失|日期无效|交易时间未通过|超出付款区间|付款日期相差|相差超过5个自然日|交易时间缺失|日期待核实/.test(line) ? '日期'
      : /付款方式|币种均与|可核对实收登记只有/.test(line) ? '付款登记'
      : /核对应收金额|未核对应收|同额|金额|整百|相差 .*元/.test(line) ? '金额'
      : /户名|客户名|全称|个客户档案|子客户|母客户|星号/.test(line) ? '客户名'
      : /币种|外币/.test(line) ? '币种'
      : /付款计划|期次/.test(line) ? '付款计划'
      : /付款登记|已关联|付款方式/.test(line) ? '付款登记'
      : /结算单元|项目/.test(line) ? '结算单元' : '核对说明'
    add(label,line.replace(/^(金额|交易时间|客户名|付款登记|付款计划|结算单元)：/, (prefix,key) =>
      key===label || key==='交易时间' && label==='日期' ? '' : prefix),warning)
  }
  if (row.account===icbc && (row.icbc_detail_amount || row.icbc_transaction_amount))
    add('金额','收支详情 '+(row.icbc_detail_amount||'待核实')+'，交易金额 '+(row.icbc_transaction_amount||'待核实'))
  if (row.account===shop && (row.shop_payment_amount || row.shop_actual_amount) && !evidence.includes('用户实付金额 '+row.shop_actual_amount))
    add('金额','支付金额 '+(row.shop_payment_amount||'待核实')+'，用户实付金额 '+(row.shop_actual_amount||'未提供'))
  const amount = [row.currency,row.amount].filter(v=>v!=null&&v!=='').join(' ')
  if (row.registered_link?.start_date) {
    const {start_date,end_date} = row.registered_link
    add('日期','付款登记 '+start_date+(end_date && start_date!==end_date?' 至 '+end_date:''))
  }
  const skipped = /未重复核对|未继续核对|未再次核对/.test(evidence)
  if (!groups.get('金额').length) add('金额', !row.amount ? '待核实原图金额'
    : skipped ? '本次未继续比对' : row.registered_link ? '已关联原付款登记' : '未记录金额比对结果')
  if (row.amount && !groups.get('金额').some(i=>i.text.includes(amount)))
    groups.get('金额').unshift({text:amount})
  if (!groups.get('日期').length) add('日期', !row.at ? '未取得有效交易日期'
    : skipped ? '本次未继续比对' : /同额 0 条|没有同金额的付款登记/.test(evidence)
      ? '无同额付款登记可比对日期' : '未记录日期比对结果')
  if (transactionTime) groups.get('日期').unshift({text:transactionTime})
  const checks = accountChecks(row.account,evidence)
  return {sections:Array.from(groups,([label,items])=>({label,items,other:checks[label]||[]}))}
}
