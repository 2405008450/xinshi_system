import { certificateSelection, certificateTitleRules } from './translationCertificate.js'

export function pageLabel(numbers = []) {
  const ranges = []
  for (const n of numbers) {
    const last = ranges.at(-1)
    if (last && last[1] === n - 1) last[1] = n
    else ranges.push([n, n])
  }
  return ranges.map(([a, b]) => a === b ? a : a + '–' + b).join('、')
}

// 后端按本次新单顺序返回，每次只在还有未分配页时追加原单。已拆页不再计入。
export function splitGroups(pages, groups) {
  const assigned = new Set(groups.flat())
  const remaining = pages.filter(item => !item.child_no && !assigned.has(item.page)).map(item => item.page)
  return remaining.length ? [...groups, remaining] : groups
}

export function validDocuments(value) {
  return /^\d{1,8}$/.test(String(value)) && Number(value) >= 1
}

// 手动改类时只累计本组证件标题的实际命中次数，历史逐页信息缺少特征时沿用识别份数。
const titleFields = Object.entries(certificateTitleRules)
function countTitles(numbers, byPage) {
  const counts = {}
  for (const number of numbers) {
    const page = byPage.get(number)
    for (const [category, {field}] of titleFields) {
      // 逐页特征仅保存命中项。字段缺失表示 0 次，整组累计后才应用 1 份下限。
      if (page.certificate_features) {
        const count = page.certificate_features[field]
        counts[category] = (counts[category] || 0) + (validDocuments(count) ? Number(count) : 0)
      } else if (page.certificate?.category === category && validDocuments(page.certificate.documents)) {
        counts[category] = (counts[category] || 0) + Number(page.certificate.documents)
      }
    }
  }
  return counts
}

export function reviewRows(pages, groups, items) {
  const expected = splitGroups(pages, groups)
  if (!Array.isArray(items) || items.length !== expected.length) throw new Error('拆页预览数量不符，请重新核对。')
  const byPage = new Map(pages.map(row => [row.page, row]))
  return items.map((item, index) => {
    const numbers = expected[index]
    if (JSON.stringify(numbers) !== JSON.stringify(item.pages)) throw new Error('拆页预览页码不符，请重新核对。')
    const certificate = certificateSelection(item.certificate)
    const documents = item.certificate?.documents
    if (!certificate || !validDocuments(documents)) throw new Error('未取得有效的证件分类或份数，请重新提取。')
    // 每页单独识别都有至少一份的下限，不能把各页的份数相加代替整组户主次数。
    const household = item.household_certificate
    if (household && (household.category !== '户口簿' || !validDocuments(household.documents) || household.documents > numbers.length)) {
      throw new Error('户口簿的识别份数与分组页数不符，请重新提取。')
    }
    return {
      pages:numbers, label:pageLabel(numbers), remaining:index === groups.length,
      characters:numbers.reduce((sum, n) => sum + byPage.get(n).characters_no_spaces, 0),
      household:household && { certificate:certificateSelection(household), documents:household.documents },
      certificate, documents, titleCounts:countTitles(numbers, byPage),
      original:{certificate, documents}, bankVariant:certificate.variant,
    }
  })
}

// 份数与证件下拉独立。改流水版本或点击“已核实”不能重置用户手填的份数。
export function setGroupCategory(row, value) {
  if (!value?.category) return
  const next = certificateSelection(value)
  if (next.category === row.certificate.category) {
    if (next.category === '银行流水') row.bankVariant = next.variant
    row.certificate = next
    return
  }
  if (next.category === row.original.certificate.category) {
    row.documents = row.original.documents
    row.certificate = { ...row.original.certificate }
  } else if (next.category === '户口簿') {
    // 老版本预览没有分组建议，沿用无户主命中时的最低份数。
    row.documents = row.household?.documents ?? 1
    row.certificate = row.household ? { ...row.household.certificate } : next
  } else {
    const hits = row.titleCounts?.[next.category]
    row.documents = hits != null ? Math.max(1, hits)
      : ['身份证', '其余各类证明文件'].includes(next.category) ? 1 : row.pages.length
    row.certificate = next
  }
  if (next.category === '银行流水') row.certificate.variant = row.bankVariant || null
}

export function splitCertificatePayload(rows) {
  if (!rows.length || rows.some(row => !validDocuments(row.documents) || !row.certificate?.category)) return null
  return rows.map(row => ({ ...certificateSelection(row.certificate), documents:Number(row.documents) }))
}

export function splitPriceText(price) {
  const number = (value, amount = false) => {
    if (value == null || value === '' || !Number.isFinite(Number(value))) return '—'
    return Number(value).toLocaleString('zh-CN', {
      minimumFractionDigits:amount ? 2 : 0, maximumFractionDigits:amount ? 2 : 4,
    })
  }
  const unit = price.unit ? '/' + price.unit : ''
  return number(price.unit_price) + ' 元' + unit + ' × ' + number(price.quantity) + ' = ' + number(price.amount, true) + ' 元'
}
