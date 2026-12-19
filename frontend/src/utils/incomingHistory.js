import { businessDateTimeInputValue } from './dateTime.js'

export function sourceAmount(row) {
  return row.amount || row.duplicate_payment?.amount || row.possible_income || row.unverified_amount || row.ocr_income
}

// 只归并当前查询的展示行。身份和金额证据不足时不猜测，也不改变后台核对或撤销使用的流水键。
function displayKey(row, price) {
  const name = row.payer
  const currency = row.currency ?? 'CNY'
  if (!name?.trim() || !row.at || !price || !currency) return null
  const date = businessDateTimeInputValue(row.at).slice(0, 10)
  const amount = String(price).normalize('NFKC').replace(/[\s,]/g, '').replace(/^[+¥]+/, '')
  if (!date || !/^\d+(\.\d+)?$/.test(amount)) return null
  const [whole, fraction = ''] = amount.split('.')
  // 不同收款账户的同日、同名、同额进账必须分别保留。
  return JSON.stringify([row.account, name, currency, whole.replace(/^0+(?=\d)/, ''), fraction.replace(/0+$/, ''), date])
}

// 收支冲突的原表收入不是可入账金额，只能凭同银行、对方账号和完整交易时刻归档。
function bankRowKey(row, key) {
  if (!key || !row.account || !row.counterparty?.trim() || row.date_only ||
      !/[ T]\d{2}:\d{2}:\d{2}/.test(row.at)) return null
  const fraction = (row.at.match(/:\d{2}\.(\d+)/)?.[1] || '').replace(/0+$/, '')
  return JSON.stringify([key, row.account, row.counterparty, businessDateTimeInputValue(row.at), fraction])
}

export function recognitionIssue(row) {
  if (row.fingerprint || row.target || row.excluded || row.manual_edit || row.manual_input) return ''
  if (row.recognition_issue) return row.recognition_issue
  if (!row.line && (!row.reason || row.reason === '待人工录入流水')) {
    return '尚无可用的提取结果，请查看原图并重新提取或人工填写'
  }
  if (row.reason && row.reason !== '待人工录入流水') return row.reason
  return '未能识别完整流水，请核实原图中的户名、交易时间及收入金额'
}

function extractionStamp(row) {
  const value = row.extracted_at || row.processed_at
  if (!value) return ''
  const local = businessDateTimeInputValue(value)
  return local + (String(value).match(/\.(\d+)/)?.[1] || '').padEnd(6, '0')
}

const sourceKey = r => r?.receipt && r.image && r.line != null ? JSON.stringify([r.receipt,r.image,r.line]) : null
const newestFirst = (a,b) => extractionStamp(b).localeCompare(extractionStamp(a)) ||
  Number(!!a.archived_override) - Number(!!b.archived_override) || (b.line || 0) - (a.line || 0)
const activePayment = row => row.target && !row.archived_override && !row.excluded && row.resolution !== '已取消核对'

// 旧接口没有提供原付款行号。仅当同组中能唯一确定同账户、同结算单的有效付款时才归入。
function legacyPayment(group, row) {
  const {label, period, stage, mid_no} = row.duplicate_payment
  const matches = group?.filter(r => activePayment(r) && r.account === row.account &&
    (!label || label === (r.target.label || r.target.orderNo)) &&
    (!period || period === r.target.period) && (!stage || stage === (r.stage || 'full')) &&
    (!mid_no || mid_no === r.target.mid_no))
  return matches?.length === 1 ? matches[0] : null
}

export function incomingHistoryView(entries) {
  const groups = new Map()
  const confirmed = new Set()
  const anomalies = new Set()
  const originals = new Map(), linked = new Set(), duplicates = [], detached = []
  const indexed = entries.filter(row => {
    if (!row.duplicate_payment && !row.duplicate_of) return true
    duplicates.push(row)
    return false
  }).map(row => {
    const price = row.amount || row.possible_income || row.unverified_amount
    const pending = !price && row.ocr_income && !row.fingerprint && !row.manual_edit && !row.excluded
    const key = displayKey(row, pending ? row.ocr_income : price)
    const bankKey = bankRowKey(row, key)
    if (bankKey && row.amount && !row.excluded && !row.archived_override) confirmed.add(bankKey)
    return {row, key, bankKey, pending}
  })
  // 保持查询结果的原顺序，未找到同笔完整记录的异常行仍可单独核实。
  for (const {row, key, bankKey, pending} of indexed) {
    if (pending && confirmed.has(bankKey)) anomalies.add(row)
    // 待核冲突须独立展示，否则同日、同户名、同额的其他流水会遮住冲突入口。
    const groupKey = row.recheck_conflict && !row.target && !row.archived_override && !row.excluded ? row : (pending && !anomalies.has(row) ? bankKey : key) ?? row
    if (!groups.has(groupKey)) groups.set(groupKey, [])
    groups.get(groupKey).push(row)
    if (activePayment(row) && sourceKey(row)) originals.set(sourceKey(row), {row, groupKey})
  }
  // 重复流水只能归入原付款历史。按批次查询时，原付款可能不在本次查询范围内。
  for (const row of duplicates) {
    const source = originals.get(sourceKey(row.duplicate_of))
    const group = groups.get(row.duplicate_of ? source?.groupKey : displayKey(row,sourceAmount(row)))
    const original = row.duplicate_of ? source?.row : legacyPayment(group, row)
    if (original && original.account === row.account) {
      linked.add(original)
      group.push(row)
    } else detached.push(row)
  }
  const rows = Array.from(groups.values(), group => {
    if (group.length === 1) return group[0]
    group.sort(newestFirst)
    // 新批次可能还包含同名同额的识别异常行或已覆盖快照，仍须把实际登记的付款留在主表。
    const latest = group.find(row => linked.has(row)) ||
      group.find(row => !row.archived_override && !anomalies.has(row)) || group[0]
    return { ...latest, previousExtractions: group.filter(row => row !== latest) }
  })
  return {rows, detached:detached.sort(newestFirst), duplicateCount:duplicates.length}
}

export function latestIncomingRows(entries) {
  return incomingHistoryView(entries).rows
}

export const extractionKey = row => [row.account, row.receipt, row.image, row.extracted_at].join('/')

// 接口已返回全部流水和覆盖快照。按需取最近的批次，不为每行创建下拉选项。
export function recentExtractions(entries, keys, limit, imageKey = '') {
  const accounts = new Set(keys)
  const result = []
  const present = new Set()
  for (const row of entries) {
    if (!row.extracted_at || !row.image || !accounts.has(row.account)) continue
    if (imageKey && row.account + '/' + row.image !== imageKey) continue
    const key = extractionKey(row)
    if (present.has(key)) continue
    // 后端统一输出 +08:00。补齐小数部分，避免同秒的微秒级提取失序。
    const stamp = row.extracted_at.replace(/(?:\.(\d+))?\+08:00$/, (_, digits = '') => '.' + digits.padEnd(6, '0'))
    let low = 0, high = result.length
    while (low < high) {
      const mid = (low + high) >>> 1
      const item = result[mid]
      if (stamp > item.stamp || (stamp === item.stamp && key > item.key)) high = mid
      else low = mid + 1
    }
    if (low > limit) continue
    result.splice(low, 0, { key, stamp, row })
    present.add(key)
    if (result.length > limit + 1) present.delete(result.pop().key)
  }
  return { items: result.slice(0, limit), more: result.length > limit }
}

// 在同一组内按收款渠道展示提取规模。历史覆盖也属于一次提取，只有有效流水计入进账。
export function incomingAccountBreakdown(keys, entries, income) {
  const accounts = new Map(keys.map(key => [key, {key, images:new Set(), batches:new Set(), count:0}]))
  for (const row of entries) {
    const channel = accounts.get(row.account)
    if (!channel || !row.image || !row.extracted_at) continue
    channel.images.add(row.image)
    channel.batches.add(extractionKey(row))
  }
  for (const row of income) {
    const channel = accounts.get(row.account)
    if (channel) channel.count++
  }
  return [...accounts.values()].map(({key, images, batches, count}) =>
    ({key, images:images.size, batches:batches.size, count}))
}
