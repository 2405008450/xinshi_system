import { projectFolderModules } from './chatFolderPreferences.js'
import { getProjectStatusOptions } from './projectStatus.js'

const labels = { translation: '笔译', annotation: '标注', interpretation: '口译', recruitment: '招聘' }

export const mineProjectTypes = projectFolderModules.map(key => ({
  key,
  label: labels[key],
  options: [
    ...getProjectStatusOptions(key),
    ...(key === 'recruitment' ? [{ value: 'full_time_dispatch', label: '全职外派（历史状态）' }] : []),
    { value: '__unset', label: '未设置状态' },
  ],
}))

export function normalizeMineStatuses(input) {
  return Object.fromEntries(mineProjectTypes.map(({ key, options }) => {
    const selected = new Set(Array.isArray(input?.[key]) ? input[key] : [])
    return [key, options.map(item => item.value).filter(value => selected.has(value))]
  }))
}

export function mineStatusParams(input) {
  return Object.fromEntries(Object.entries(normalizeMineStatuses(input))
    .filter(([, values]) => values.length)
    .map(([key, values]) => [key + '_statuses', values.join(',')]))
}
