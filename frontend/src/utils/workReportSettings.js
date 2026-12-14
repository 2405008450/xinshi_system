export const REPORT_SETTINGS_CHANGED='work-report-settings-changed'
export const reportSettingsKey=owner=>`work-report-settings:${owner||'anonymous'}`
export function readReportSettings(storage,owner){
 try{return {unfinishedMode:JSON.parse(storage.getItem(reportSettingsKey(owner))||'null')?.unfinishedMode==='automatic'?'automatic':'copy'}}catch{return {unfinishedMode:'copy'}}
}
export function writeReportSettings(storage,owner,value){
 const settings={unfinishedMode:value?.unfinishedMode==='automatic'?'automatic':'copy'}
 storage.setItem(reportSettingsKey(owner),JSON.stringify(settings))
 return settings
}
