export const REPORT_SETTINGS_CHANGED='work-report-settings-changed'
export const reportSettingsKey=owner=>`work-report-settings:${owner||'anonymous'}`
export const reportRegions = { idle:'休息时间', lunch:'中午加班', dinner:'晚餐', leave:'工作时间请假' }
function normalizeSettings(value){
 return {
  unfinishedMode:value?.unfinishedMode==='automatic'?'automatic':'copy',
  expandedRegions:Object.keys(reportRegions).filter(key=>Array.isArray(value?.expandedRegions)&&value.expandedRegions.includes(key))
 }
}
export function readReportSettings(storage,owner){
 try{return normalizeSettings(JSON.parse(storage.getItem(reportSettingsKey(owner))||'null'))}catch{return normalizeSettings()}
}
export function writeReportSettings(storage,owner,value){
 const settings=normalizeSettings({...readReportSettings(storage,owner),...value})
 storage.setItem(reportSettingsKey(owner),JSON.stringify(settings))
 return settings
}
