// 清空仅修改当前表单，不发送保存或删除请求。
export const interpreterTabFields = [
  'requiredInterpreterGender', 'requiredInterpretationLevel', 'interpreterRequirements',
  'interpreterHeightRequirement', 'interpreterAppearanceRequirement', 'interpreterDressRequirement',
  'interpreterAssignments',
]
const protectedProjectFields = new Set([
  'id', 'orderNo', 'projectDate', 'projectDateAdjustments', 'demandReleaseKey',
  'projectStatus', 'currentClientManager', 'clientManagerId', 'clientManagerChangeReason',
  'cancellationDetails', 'statusChangeReason',
])
export function clearInterpretationTab(form, tab, defaults) {
  if (!['project', 'interpreters'].includes(tab)) return false
  const interpreterFields = new Set(interpreterTabFields)
  const fields = Object.keys(defaults).filter(key => tab === 'interpreters'
    ? interpreterFields.has(key)
    : !interpreterFields.has(key) && !protectedProjectFields.has(key))
  for (const key of fields) {
    const value = defaults[key]
    form[key] = value && typeof value === 'object' ? JSON.parse(JSON.stringify(value)) : value
  }
  return true
}
