// LLM API 用量导入：解析 CSV / Excel 粘贴内容，自动识别列，按「月份 × 项目 × 模型」汇总。
// 只依赖纯 JS，便于 node 测试。

// 解析 CSV（逗号）或 Excel 粘贴（制表符），支持双引号转义与单元格内换行。
export function parseDelimited(text) {
  const src = text.replace(/^\uFEFF/, '')
  const firstLine = src.split(/\r?\n/, 1)[0] || ''
  const sep = firstLine.includes('\t') ? '\t' : (firstLine.split(';').length > firstLine.split(',').length ? ';' : ',')
  const rows = []
  let row = [], cell = '', quoted = false
  for (let i = 0; i < src.length; i++) {
    const ch = src[i]
    if (quoted) {
      if (ch === '"' && src[i + 1] === '"') { cell += '"'; i++ }
      else if (ch === '"') quoted = false
      else cell += ch
      continue
    }
    if (ch === '"' && cell === '') quoted = true
    else if (ch === sep) { row.push(cell); cell = '' }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && src[i + 1] === '\n') i++
      row.push(cell); cell = ''
      if (row.some(c => c.trim() !== '')) rows.push(row)
      row = []
    } else cell += ch
  }
  row.push(cell)
  if (row.some(c => c.trim() !== '')) rows.push(row)
  if (!rows.length) return { header: [], rows: [] }
  const header = rows[0].map(h => h.trim())
  return { header, rows: rows.slice(1).map(r => header.map((_, i) => (r[i] ?? '').trim())) }
}

// 字段识别的优先顺序：越靠前越优先。OpenRouter 导出用 snake_case，GCP 账单导出用英文标题。
export const FIELDS = {
  date: ['month', 'invoice month', 'invoice.month', '月份', '账单月份', 'created_at', 'date', 'usage start date', 'usage_start_time', 'start time', 'timestamp', '日期', '时间'],
  project: ['project', '项目', 'app_name', 'app', 'api_key_name', 'key name', 'api key', 'project name', 'project.name', 'project id', 'project.id', 'user'],
  model: ['model', '模型', 'model_permaslug', 'model_name', 'sku description', 'sku.description', 'sku'],
  input: ['input_tokens', 'input tokens', 'tokens_prompt', 'prompt_tokens', 'native_tokens_prompt', '输入 token', '输入token', '输入'],
  output: ['output_tokens', 'output tokens', 'tokens_completion', 'completion_tokens', 'native_tokens_completion', '输出 token', '输出token', '输出'],
  requests: ['requests', 'request_count', 'requests_count', 'calls', 'count', '请求数', '请求次数', '调用次数'],
  cost: ['cost_total', 'total_cost', 'cost ($)', 'cost', 'unrounded cost ($)', 'total_usage', '费用', '金额', '花费'],
  credits: ['credits ($)', 'credits', 'credit amount', '赠金抵扣'],
  currency: ['currency', 'currency code', '币种']
}
export const FIELD_LABELS = { date: '日期 / 月份', project: '项目', model: '模型', input: '输入 Token', output: '输出 Token', requests: '请求数', cost: '费用', credits: '抵扣（赠金/Credits）', currency: '币种' }

const norm = s => s.toLowerCase().replace(/\s+/g, ' ').trim()

export function autoMap(header) {
  const used = new Set()
  const map = {}
  const names = header.map(norm)
  for (const [field, candidates] of Object.entries(FIELDS)) {
    let index = -1
    for (const c of candidates) {
      index = names.findIndex((n, i) => !used.has(i) && n === c)
      if (index >= 0) break
    }
    if (index < 0) {
      for (const c of candidates) {
        // 模糊匹配只用较长的英文名或中文名，避免 count 匹配到 account 这类误判。
        if (c.length < 6 && !/[\u4e00-\u9fa5]/.test(c)) continue
        index = names.findIndex((n, i) => !used.has(i) && n.includes(c))
        if (index >= 0) break
      }
    }
    map[field] = index
    if (index >= 0) used.add(index)
  }
  return map
}

// 把单元格里的日期变成 UTC+8 的月份：带时区的时间戳先换算到香港时间；支持 202612 这类账单月份。
export function toMonth(value) {
  const v = String(value || '').trim()
  if (!v) return ''
  if (/^\d{6}$/.test(v)) return `${v.slice(0, 4)}-${v.slice(4)}`
  if (/T\d{2}:\d{2}/.test(v) && /(Z|[+-]\d{2}:?\d{2})$/.test(v)) {
    const t = Date.parse(v)
    if (!Number.isNaN(t)) return new Date(t + 8 * 3600e3).toISOString().slice(0, 7)
  }
  const m = v.match(/^(\d{4})[-/.年](\d{1,2})/)
  return m ? `${m[1]}-${m[2].padStart(2, '0')}` : ''
}

const num = v => {
  const s = String(v ?? '').replace(/[,$¥￥€\s]/g, '').replace(/^\((.*)\)$/, '-$1')
  if (s === '' || s === '-') return null
  const n = Number(s)
  return Number.isFinite(n) ? n : null
}

// 按月份 × 项目 × 模型汇总；没有请求数列且是逐条明细（日期带时间）时，按行数计请求数。
export function aggregateUsage(table, map, { byModel = true, fallbackMonth = '', defaultProject = '', currency = 'USD', netCredits = true } = {}) {
  const groups = new Map()
  const skipped = []
  const rowLevel = map.requests < 0 && map.date >= 0 && table.rows.some(r => /\d{2}:\d{2}/.test(r[map.date] || ''))
  const pick = (r, f) => map[f] >= 0 ? r[map[f]] : ''
  table.rows.forEach((r, index) => {
    const month = toMonth(pick(r, 'date')) || fallbackMonth
    if (!month) { skipped.push({ index: index + 2, reason: '缺少月份' }); return }
    const project = (pick(r, 'project') || defaultProject).slice(0, 100)
    const model = byModel ? pick(r, 'model').slice(0, 150) : ''
    const key = [month, project, model].join('\u0001')
    const g = groups.get(key) || { month, project, model, input_tokens: null, output_tokens: null, requests: null, cost: null, currency: (pick(r, 'currency') || currency).toUpperCase().slice(0, 3), rows: 0 }
    const add = (field, value) => { if (value != null) g[field] = (g[field] ?? 0) + value }
    add('input_tokens', num(pick(r, 'input')))
    add('output_tokens', num(pick(r, 'output')))
    add('requests', map.requests >= 0 ? num(pick(r, 'requests')) : rowLevel ? 1 : null)
    const cost = num(pick(r, 'cost'))
    const credits = netCredits ? num(pick(r, 'credits')) : null
    if (cost != null || credits != null) add('cost', (cost ?? 0) + (credits ?? 0))
    g.rows++
    groups.set(key, g)
  })
  const items = [...groups.values()].map(g => ({
    ...g,
    input_tokens: g.input_tokens == null ? null : Math.round(g.input_tokens),
    output_tokens: g.output_tokens == null ? null : Math.round(g.output_tokens),
    requests: g.requests == null ? null : Math.round(g.requests),
    cost: g.cost == null ? null : Math.round(g.cost * 10000) / 10000
  })).sort((a, b) => a.month.localeCompare(b.month) || a.project.localeCompare(b.project) || (b.cost ?? 0) - (a.cost ?? 0))
  return { items, skipped, rowLevel }
}
