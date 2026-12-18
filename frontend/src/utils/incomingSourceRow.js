import { singleReceiptAccounts, cmbAccounts, alipay, wechat } from './incomingAccounts.js'
import { matchesSearchFields, searchTerms } from './searchMatching.js'

// 与“查看原表”共用同一份提取版本。历史行缺少版本时不能取当前表顶替。
export function sourceTableRequest(row) {
  if (!row.account || !row.receipt || !row.image) return null
  if ((row.archived_override || row.source_line) && row.source_event == null) return null
  const params = { line: row.line }
  if (row.source_event != null) params.event_index = row.source_event
  return {
    url: ['/finance-payment-screenshots', row.account, row.receipt, 'source', row.image].join('/'),
    params,
  }
}

const text = cell => String((typeof cell === 'object' ? cell?.text : cell) ?? '').trim()
const lineText = row => row.map(text).filter(Boolean).join('  ')
const field = (label, value) => ({ label, value: value || '-' })
const columnLabel = index => '第 ' + (index + 1) + ' 列'

// OCR 的合并格仅在左上角存一次。按列带入跨行内容，不能把下一格的金额对到日期上。
function* sourceLines(rows, layout) {
  const columns = []
  let labels = []
  for (let i = 0; i < rows.length; i++) {
    let col = 0
    for (const cell of rows[i]) {
      while (columns[col]?.end > i) col++
      const span = Math.max(1, Number(cell.colspan) || 1)
      const entry = { cell, col, span, end: i + Math.max(1, Number(cell.rowspan) || 1) }
      for (let n = 0; n < span; n++) columns[col++] = entry
    }
    const names = columns.map(c => c.end > i ? text(c.cell) : '')
    const heading = names.join('').replace(/\s/g, '')
    const header = (i === 0 && ['bank_columns', 'pingan_web', 'pingan_mobile'].includes(layout)) ||
      (/交易时间|交易日期|记账日期|对方户名/.test(heading) && /金额|收入|支出|贷方|币种/.test(heading))
    const entries = columns.filter((entry, col) => entry.col === col && entry.end > i)
    yield { number:i+1, entries, header, labels }
    if (header) labels = names
  }
}

const normalized = value => String(value ?? '').normalize('NFKC').replace(/(\d),(?=\d{3}(?:\D|$))/g, '$1')
const cellValues = cell => [text(cell), cell.ocr_original, ...(cell.ocr_candidates || [])]
  .filter(Boolean).map(value => normalized(value).replace(/\s/g, ''))

export function searchSourceTable(table, keyword) {
  const terms = searchTerms(normalized(keyword))
  if (!terms.length) return table.rows.map((cells, i) => ({number:i+1, cells}))
  const query = terms.join(' ')
  const rows = [], displayed = new Map()
  let heading
  // 只在筛选副本里重新计算跨行高度。即使原合并格的首行未命中，仍显示共享日期等信息。
  function append(line) {
    const cells = []
    for (const entry of line.entries) {
      const previous = displayed.get(entry)
      if (previous) {
        previous.rowspan++
        continue
      }
      const cell = { ...entry.cell, rowspan:1, hit:!line.header &&
        terms.some(term => matchesSearchFields(cellValues(entry.cell), term)) }
      displayed.set(entry, cell)
      cells.push(cell)
    }
    rows.push({ number:line.number, cells, header:line.header })
  }
  for (const line of sourceLines(table.rows, table.layout)) {
    if (line.header) {
      heading = line
      continue
    }
    if (!matchesSearchFields(line.entries.flatMap(entry => cellValues(entry.cell)), query)) continue
    if (heading) {
      append(heading)
      heading = null
    }
    append(line)
  }
  return rows
}

function tableLine(rows, index, layout) {
  let target
  for (const line of sourceLines(rows, layout)) {
    if (line.number === index + 1) { target = line; break }
  }
  const { entries, labels } = target
  const fields = [], notes = []
  entries.forEach(({ cell, col, span }) => {
    const label = [...new Set(labels.slice(col, col + span).filter(Boolean))].join(' / ')
    fields.push(field(label || columnLabel(col), text(cell)))
    if (cell.ocr_original) notes.push(field('初次识别户名', cell.ocr_original))
    if (cell.ocr_candidates?.length) notes.push(field('待核实户名', cell.ocr_candidates.join('、')))
    if (cell.ocr_lines?.length) notes.push(field('本笔原文', cell.ocr_lines.map(lineText).join('\n')))
  })
  return fields.concat(notes)
}

export function sourceRowFields(table, row) {
  const index = (row.source_line || row.line) - 1
  if (!Number.isInteger(index) || index < 0) return []
  const rows = table?.rows
  if (!rows?.[index]) {
    return (row.original_cells || []).map((value, i) => field(columnLabel(i), text(value)))
  }
  // 单笔手机详情中的行号只指向金额，其他行也是该笔的原文。
  if (singleReceiptAccounts.includes(row.account)) {
    return rows.flatMap((cells, i) => {
      const values = cells.map(text).filter(Boolean)
      if (!values.length) return []
      return [values.length > 1 ? field(values[0], values.slice(1).join('  '))
        : field('第 ' + (i + 1) + ' 行', values[0])]
    })
  }
  if (row.account in cmbAccounts || row.account === alipay || row.account === wechat) {
    // 列表截图中的日期可由同日多笔共用。只附带紧邻的时间行，不把下一笔合进来。
    const fields = []
    if (row.account !== alipay) {
      for (let i = index - 1; i >= 0; i--) {
        const day = lineText(rows[i])
        if (/^(?:20\d{2}[年./-])?\d{1,2}[月./-]\d{1,2}日?$/.test(day.replace(/\s/g, ''))) {
          fields.push(field('日期', day))
          break
        }
      }
    }
    const current = lineText(rows[index])
    fields.push(field('流水原文', current))
    const clock = /\d{1,2}[:：]\d{2}/
    const below = lineText(rows[index + 1] || [])
    if (!clock.test(current) && clock.test(below) && !/来自|[+＋¥￥]\s*\d/.test(below)) {
      fields.push(field('时间行', below))
    }
    return fields
  }
  return tableLine(rows, index, table.layout)
}
