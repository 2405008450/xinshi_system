import { businessDateTimeInputValue } from './dateTime.js'

export const updateTip = '12.24晚按新规则的调整'
// 仅供渲染和检索。核对状态、通知、编辑与提交始终使用原记录。
export function displayRow(row) {
  if (!row?.display_update || row.archived_override || row.excluded || row.duplicate_payment || row.duplicate_of) return row
  return {...row, ...row.display_update}
}

// 仅供展示。疑似时间和原文金额不能替代 at、amount 或参与查重。
const evidenceText = value => Array.isArray(value)
  ? value.map(item=>item?.text).filter(Boolean).join(' / ') : String(value || '')

export function timeEvidence(row) {
  if(row.at)return ''
  const evidence=row.shop_evidence||row.icbc_evidence||row.boc_evidence||row.abc_evidence
  return (row.ocr_time_text||evidenceText(evidence?.time)).trim()
    .replace(/^(20\d{2}[-./]\d{2}[-./]\d{2})(?=\d{2}:)/,'$1 ')
}

export function timeParts(row) {
  const raw=timeEvidence(row)
  // 校验可读的日期和时分，不补年份或秒，不改写原始数字。
  const match=raw.match(/^(20\d{2})[-./年](\d{1,2})[-./月](\d{1,2})(?:日|\s+|T|$)\s*(.*)$/)
  if(!match)return {uncertain:raw||'未识别到交易时间'}
  const [,year,month,day,clock]=match
  const date=[year,month.padStart(2,'0'),day.padStart(2,'0')].join('-')
  const stamp=Date.parse(date+'T00:00:00Z')
  if(!Number.isFinite(stamp)||new Date(stamp).toISOString().slice(0,10)!==date ||
     date>businessDateTimeInputValue().slice(0,10))return {uncertain:raw}
  if(clock.includes(' / '))return {uncertain:raw}
  const partial=clock.match(/^([01]\d|2[0-3]):([0-5]\d):(.+)$/)
  if(partial&&!/^[0-5]\d$/.test(partial[3]))return {read:date+' '+partial[1]+':'+partial[2],uncertain:'秒 '+partial[3]}
  return {read:date,uncertain:clock||'时分未识别'}
}

export function partialTransactionTime(row, data) {
  if (!row || row.at) return ''
  const day = data?.comparison_day || timeParts(row).read?.slice(0,10)
  if (day) return day + '（时分待核实）'
  const raw = data?.comparison_clock || timeEvidence(row)
  return /^(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(raw) ? raw + '（日期待核实）' : ''
}

export function amountEvidence(row) {
  const result=[]
  const field=(label,value,raw,conflict=false)=>{
    const text=value||evidenceText(raw)
    result.push({label,text:text||'未识别',warn:!value||conflict})
  }
  if(row.fingerprint||row.manual_input||row.manual_edit)return result
  if(row.shop_evidence||row.icbc_evidence){
    const shop=!!row.shop_evidence
    const ev=row.shop_evidence||row.icbc_evidence
    const a=shop?row.shop_payment_amount:row.icbc_detail_amount
    const b=shop?row.shop_actual_amount:row.icbc_transaction_amount
    const conflict=!!a&&!!b&&a!==b
    field(shop?'支付金额':'收支详情',a,shop?ev.payment:ev.detail,conflict)
    if(!shop||b||ev.actual?.length)field(shop?'用户实付金额':'交易金额',b,shop?ev.actual:ev.transaction,conflict)
  }else if(!row.amount&&!row.duplicate_payment?.amount){
    const issue=row.recognition_issue||row.reason||''
    const onlyIdentity=/^(交易时间缺失|未识别到对方户名|中行交易时间)/.test(issue)
    const raw=row.boc_evidence?.amount||row.abc_evidence?.amount||row.ocr_amount_text
    const known=row.ocr_income||row.boc_evidence?.amount
    field(row.boc_evidence?.title||'原表金额',onlyIdentity&&known,row.possible_income||row.unverified_amount||row.ocr_income||raw)
  }
  return result
}

export function payerUncertain(row){
  return !!(row.payer_review||row.payer_candidates?.length||row.masked_payer||row.mask_priority||
    (!row.fingerprint&&/户名|客户名称/.test(row.recognition_issue||row.reason||'')))
}
