import { businessDateTimeInputValue as localTime } from './dateTime.js'

export function statusTimeOnSelect(status, baseline, now = new Date()) {
  return baseline?.projectStatus === status && baseline.statusEffectiveOn
    ? localTime(baseline.statusEffectiveOn)
    : localTime(now)
}

export function statusTimePayload(form, baseline) {
  // 日期控件只精确到秒，保存其他字段时保留原始小数秒。
  if (baseline?.statusEffectiveOn && baseline.projectStatus === form.projectStatus
    && localTime(baseline.statusEffectiveOn) === form.statusEffectiveOn) {
    return baseline.statusEffectiveOn
  }
  return form.statusEffectiveOn.replace(' ', 'T') + '+08:00'
}

export function needsStatusTimeConfirmation(baseline, status, time) {
  if (!baseline?.statusEffectiveOn) return false
  const previous = localTime(baseline.statusEffectiveOn)
  return time < previous || (time === previous && status !== baseline.projectStatus)
}
