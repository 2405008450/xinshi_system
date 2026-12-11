// 这里只为批量粘贴提供候选，不代替用户确认，也不用于列表搜索。
export const normalizeDirectionLanguage = value => String(value || '').normalize('NFKC')
  .toLocaleLowerCase().replace(/[\s()（）\[\]【】\-_'"“”]+/g, '')

export function cleanExcelLanguageText(value) {
  return String(value || '').replace(/\r\n?/g, '\n').replace(/\u00a0/g, ' ')
    .split(/[\t\n]+/).map(cell => cell.trim().replace(/^"([\s\S]*)"$/, '$1').replace(/""/g, '"'))
    .filter(Boolean).join('\n')
}

export function pastedLanguageEntries(value) {
  const seen = new Set()
  return cleanExcelLanguageText(value).split(/[\n；;，,、]+/).map(value => value.trim()).filter(value => {
    const key = normalizeDirectionLanguage(value)
    if (!key || seen.has(key)) return false
    seen.add(key)
    return true
  })
}

// 最长连续公共片段；要求片段分别覆盖双方至少 2/3，不能将不连续的字拼成命中。
export function contiguousLanguageScore(left, right) {
  const a = Array.from(normalizeDirectionLanguage(left)), b = Array.from(normalizeDirectionLanguage(right))
  if (!a.length || !b.length) return 0
  if (a.join('') === b.join('')) return 1
  if (Math.min(a.length, b.length) * 3 < Math.max(a.length, b.length) * 2) return 0
  let previous = new Uint16Array(b.length + 1), longest = 0
  for (const char of a) {
    const next = new Uint16Array(b.length + 1)
    for (let j = 0; j < b.length; j++) {
      if (char === b[j]) { next[j + 1] = previous[j] + 1; longest = Math.max(longest, next[j + 1]) }
    }
    previous = next
  }
  return longest * 3 >= Math.max(a.length, b.length) * 2 ? longest / Math.max(a.length, b.length) : 0
}

export function matchPastedLanguages(text, languages) {
  // 与方向下拉箭头右侧的语种来自同一目录，先按规范名称去重。
  const catalog = [...new Map(languages.filter(item => item.label && item.isActive !== false)
    .map(item => [normalizeDirectionLanguage(item.label), item])).values()]
  return pastedLanguageEntries(text).map(input => ({
    input,
    candidates: catalog.map(language => {
      const names = [language.label, language.nameZh, language.nameEn, language.shortNameZh,
        language.shortNameEn, ...(language.aliases || []), ...(language.shortcuts || [])].filter(Boolean)
      const score = Math.max(0, ...names.map(name => contiguousLanguageScore(input, name)))
      return { label: language.label, score }
    }).filter(item => item.score >= 2 / 3).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label, 'zh-CN')),
  }))
}
