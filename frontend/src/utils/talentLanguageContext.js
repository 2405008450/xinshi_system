import { languageRoleLabel } from './talentLanguageSkills.js'
import { searchTerms } from './searchMatching.js'

export function talentLanguageContext(detail, keyword = '') {
  const terms = searchTerms(keyword)
  const rows = (detail.languageSkills || []).map(item => ({
    source: `语言情况 · ${languageRoleLabel(item)}`,
    context: [item.languageLabel, item.accent && `口音：${item.accent}`, item.remarks && `备注：${item.remarks}`].filter(Boolean).join('；'),
    searchText: item.languageLabel || '',
  }))
  for (const item of detail.certificates || []) rows.push({
    source: '证书信息',
    context: [item.name, item.languageLabel && `证书语言：${item.languageLabel}`, item.issuer && `颁发机构：${item.issuer}`].filter(Boolean).join('；'),
    searchText: [item.name, item.languageLabel, item.issuer].filter(Boolean).join(' '),
  })
  if (detail.dialects?.length) rows.push({ source: '语言情况 · 方言/少数民族语原始登记', context: detail.dialects.join('、'), searchText: detail.dialects.join(' ') })
  return rows.filter(row => row.context).map(row => ({ ...row, matched: terms.some(term => row.searchText.toLowerCase().includes(term)) })).sort((a, b) => Number(b.matched) - Number(a.matched))
}

// 纯文本分段高亮，关键词中的正则、HTML 等字符均按普通文字处理。
export function languageContextSegments(value, keyword) {
  const text = String(value || ''), lower = text.toLowerCase(), terms = searchTerms(keyword)
  const spans = []
  for (const term of terms) {
    let start = lower.indexOf(term)
    while (start >= 0) { spans.push([start, start + term.length]); start = lower.indexOf(term, start + term.length) }
  }
  spans.sort((a, b) => a[0] - b[0])
  const merged = []
  for (const span of spans) {
    const last = merged.at(-1)
    if (last && span[0] <= last[1]) last[1] = Math.max(last[1], span[1])
    else merged.push([...span])
  }
  const result = []; let offset = 0
  for (const [start, end] of merged) {
    if (start > offset) result.push({ text: text.slice(offset, start), matched: false })
    result.push({ text: text.slice(start, end), matched: true }); offset = end
  }
  if (offset < text.length) result.push({ text: text.slice(offset), matched: false })
  return result
}
