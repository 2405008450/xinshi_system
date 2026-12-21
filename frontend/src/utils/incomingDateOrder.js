// 输入已是香港业务日期。用 UTC 做纯日历运算，避免浏览器时区影响星期。
export function incomingDateOrder(day) {
  if (!day) return () => 0
  const boundary = offset => {
    const cursor = new Date(day.slice(0, 10) + 'T00:00:00Z')
    const direction = Math.sign(offset)
    while (offset) {
      cursor.setUTCDate(cursor.getUTCDate() + direction)
      if (![0, 6].includes(cursor.getUTCDay())) offset -= direction
    }
    return cursor.toISOString().slice(0, 10)
  }
  day = day.slice(0, 10)
  const start = boundary(-2), end = boundary(1)
  function relevantDate(row) {
    const payment = row.registration
    if (!payment) return row.date
    if (!payment.start_date) return null
    if (payment.start_date > day) return payment.start_date
    return payment.end_date < day ? payment.end_date : day
  }
  function group(date) {
    if (!date) return 4
    if (date < start) return 2
    if (date <= day) return 0
    return date <= end ? 1 : 3
  }
  return (a, b) => {
    const x = relevantDate(a), y = relevantDate(b)
    return group(x) - group(y) || (x && y ? (x > day ? x.localeCompare(y) : y.localeCompare(x)) : 0)
  }
}
