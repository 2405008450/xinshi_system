// A successful presence response from an older backend may contain only online status.
export function workStatusLabel(status, loading = false) {
  if (loading && !status) return '班次检测中'
  if (!status?.workState) return '班次信息未返回'
  const state = { on_leave: '请假中', flexible: '灵活班次', working: '工作时间', lunch_break: '当班 · 午休中', off_hours: '非工作时间', unscheduled: '未排班', unknown: '班次暂不可用' }[status.workState] || '班次暂不可用'
  return [status.shiftLabel, status.shiftPeriods?.join('、'), state]
    .filter((value, index, values) => value && values.indexOf(value) === index).join(' · ')
}
