import { businessDateTimeInputValue } from './dateTime.js'
import { shiftBusinessDate } from './monthlyShift.js'

export function currentBusinessDate(now = new Date()) {
  return businessDateTimeInputValue(now).slice(0, 10)
}

export function presetClockDateRange(preset, now = new Date()) {
  const today = currentBusinessDate(now)
  if (preset === 'today') return { queryMode: 'day', day: today, range: [today, today] }
  if (preset === 'yesterday') {
    const yesterday = shiftBusinessDate(today, -1)
    return { queryMode: 'day', day: yesterday, range: [yesterday, yesterday] }
  }
  if (preset === 'last7') {
    const start = shiftBusinessDate(today, -6)
    return { queryMode: 'range', day: today, range: [start, today] }
  }
  if (preset === 'thisMonth') {
    const start = `${today.slice(0, 7)}-01`
    return { queryMode: 'range', day: today, range: [start, today] }
  }
  return { queryMode: 'day', day: today, range: [shiftBusinessDate(today, -6), today] }
}

export function buildClockQueryParams({ queryMode, day, range, page = 1, limit = 20 }) {
  if (queryMode === 'range') {
    const [start, end] = Array.isArray(range) ? range : []
    if (!start || !end) return null
    return { anchor: start, period: 'day', date_start: start, date_end: end, page, limit }
  }
  if (!day) return null
  return { anchor: day, period: 'day', date_start: day, date_end: day, page, limit }
}

export function clockSessionLabel(session) {
  if (session?.shift?.overtime_only) return '居家加班'
  const segment = session?.segment || 0
  const displayIndex = session?.shift?.flexible && segment >= 3 ? segment : segment + 1
  return `第${displayIndex}段`
}

export function clockRecordPunches(row) {
  if (Array.isArray(row?.sessions) && row.sessions.length > 0) {
    return row.sessions.map((session, index) => ({
      key: session.id || `${row.day}-${session.segment ?? index}`,
      label: row.sessions.length > 1 ? clockSessionLabel(session) : '',
      check_in: session.check_in || null,
      check_out: session.check_out || null,
    }))
  }
  if (row?.check_in || row?.check_out) {
    return [{
      key: `${row.day}-single`,
      label: '',
      check_in: row.check_in || null,
      check_out: row.check_out || null,
    }]
  }
  return []
}
