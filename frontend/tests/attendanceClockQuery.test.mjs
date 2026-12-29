import test from 'node:test'
import assert from 'node:assert/strict'
import {
  buildClockQueryParams,
  clockRecordPunches,
  clockSessionLabel,
  currentBusinessDate,
  presetClockDateRange,
} from '../src/utils/attendanceClockQuery.js'

test('currentBusinessDate and presets follow UTC+8 across UTC midnight', () => {
  const utcLateNight = new Date('2026-10-26T17:30:00Z') // 2026-10-27 01:30:00 +08:00
  assert.equal(currentBusinessDate(utcLateNight), '2026-10-27')

  assert.deepEqual(presetClockDateRange('today', utcLateNight), {
    queryMode: 'day',
    day: '2026-10-27',
    range: ['2026-10-27', '2026-10-27'],
  })
  assert.deepEqual(presetClockDateRange('yesterday', utcLateNight), {
    queryMode: 'day',
    day: '2026-10-26',
    range: ['2026-10-26', '2026-10-26'],
  })
  assert.deepEqual(presetClockDateRange('last7', utcLateNight), {
    queryMode: 'range',
    day: '2026-10-27',
    range: ['2026-10-21', '2026-10-27'],
  })
  assert.deepEqual(presetClockDateRange('thisMonth', utcLateNight), {
    queryMode: 'range',
    day: '2026-10-27',
    range: ['2026-10-01', '2026-10-27'],
  })
})

test('buildClockQueryParams builds single-day and date-range payloads', () => {
  assert.deepEqual(
    buildClockQueryParams({ queryMode: 'day', day: '2026-10-20', range: ['2026-10-14', '2026-10-20'], page: 1, limit: 20 }),
    { anchor: '2026-10-20', period: 'day', date_start: '2026-10-20', date_end: '2026-10-20', page: 1, limit: 20 },
  )
  assert.deepEqual(
    buildClockQueryParams({ queryMode: 'range', day: '2026-10-20', range: ['2026-10-14', '2026-10-20'], page: 2, limit: 10 }),
    { anchor: '2026-10-14', period: 'day', date_start: '2026-10-14', date_end: '2026-10-20', page: 2, limit: 10 },
  )
  assert.equal(buildClockQueryParams({ queryMode: 'day', day: '', range: [] }), null)
  assert.equal(buildClockQueryParams({ queryMode: 'range', day: '2026-10-20', range: ['2026-10-14'] }), null)
})

test('clockRecordPunches preserves multi-segment punches and open checkout', () => {
  const single = clockRecordPunches({
    day: '2026-10-26',
    sessions: [
      { id: 's1', segment: 0, check_in: '2026-10-26T09:00:00+08:00', check_out: '2026-10-26T18:30:00+08:00', shift: { code: 'early' } },
    ],
  })
  assert.equal(single.length, 1)
  assert.equal(single[0].label, '')
  assert.equal(single[0].check_in, '2026-10-26T09:00:00+08:00')
  assert.equal(single[0].check_out, '2026-10-26T18:30:00+08:00')

  const multi = clockRecordPunches({
    day: '2026-10-27',
    sessions: [
      { id: 's1', segment: 0, check_in: '2026-10-27T08:30:00+08:00', check_out: '2026-10-27T12:00:00+08:00', shift: { code: 'fixed_early_early' } },
      { id: 's2', segment: 1, check_in: '2026-10-27T13:30:00+08:00', check_out: null, shift: { code: 'fixed_early_early' } },
      { id: 's3', segment: 3, check_in: '2026-10-27T20:00:00+08:00', check_out: '2026-10-27T21:00:00+08:00', shift: { overtime_only: true } },
    ],
  })
  assert.deepEqual(
    multi.map(item => [item.label, item.check_in, item.check_out]),
    [
      ['第1段', '2026-10-27T08:30:00+08:00', '2026-10-27T12:00:00+08:00'],
      ['第2段', '2026-10-27T13:30:00+08:00', null],
      ['居家加班', '2026-10-27T20:00:00+08:00', '2026-10-27T21:00:00+08:00'],
    ],
  )
  assert.equal(clockSessionLabel({ segment: 3, shift: { flexible: true } }), '第3段')
  assert.deepEqual(clockRecordPunches({ day: '2026-10-28' }), [])
})
