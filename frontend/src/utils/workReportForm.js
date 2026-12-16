import presetCategories from '../data/workReportPresets.json' with {type:'json'}
export const projectTypes = ['笔译项目','口译项目','招聘项目','标注项目','配音项目','字幕项目','公证项目','认证项目','新咨询对接','开发任务','其他项目']
export function reportBusinessDate(value=new Date()) {const date=value instanceof Date?value:new Date(value);if(Number.isNaN(date.getTime()))return '';return new Date(date.getTime()+60*60*1000).toISOString().slice(0,10)}
export const defaultWorkCategories = presetCategories
export const retiredReportType=value=>['管理工作::填写工作报告','项目支持与质控::工作报告填写'].some(path=>value===path||value.startsWith(`${path}::`))
export function categoryValue(parent,name) {if(!name?.trim())return parent;return parent==='项目工作'&&projectTypes.includes(name)?name:`${parent}::${name}`}
export const projectCategory=value=>String(value||'').replace(/^项目工作::/,'').split('::')[0]
export function buildWorkTypeOptions(categories=defaultWorkCategories,rows=[]) {
  const groups=Object.fromEntries(Object.entries({...defaultWorkCategories,...categories}).filter(([parent])=>!retiredReportType(parent)).map(([parent,names])=>[parent,names.filter(name=>!retiredReportType(`${parent}::${name}`)&&!(['管理工作','非项目工作'].includes(parent)&&name==='开发工作'))]))
  for(const row of rows)for(const value of rowTypes(row))if(value.includes('::')){
    if(retiredReportType(value))continue
    const [parent,name,third]=value.split('::')
    if(groups[parent]&&name!=='__custom__'&&!groups[parent].includes(name))groups[parent].push(name)
    if(third){const key=`${parent}::${name}`;groups[key]||=[];if(!groups[key].includes(third))groups[key].push(third)}
  }
  return Object.entries(groups).filter(([parent])=>!parent.includes('::')).map(([parent,names])=>!names.length?{value:parent,label:parent}:({value:parent,label:parent,children:[...names.map(name=>{
    const direct={value:categoryValue(parent,name),label:name},third=groups[`${parent}::${name}`]||[]
    return third.length?{value:`__branch__::${parent}::${name}`,label:name,children:[{...direct,label:`直接使用二级：${name}`},...third.map(label=>({value:`${parent}::${name}::${label}`,label}))]}:direct
  }),...(parent!=='项目工作'?[{value:`${parent}::__custom__`,label:'其他（自定义）'}]:[]),...(rows.some(row=>rowTypes(row).includes(parent))?[{value:parent,label:parent}]:[])]}))
}
export const workTypeOptions = buildWorkTypeOptions()
export const durationOptions = Array.from({length:288},(_,i)=>(i+1)*5)
export const LUNCH_OVERTIME_START_MINUTES = 12 * 60
export const LUNCH_OVERTIME_END_MINUTES = 13 * 60 + 30
const lunchPickerDateCache = new Map()
const clockRange = (start, end) => Array.from({ length: Math.max(0, end - start + 1) }, (_, i) => start + i)
export function parseClockMinutes(value) {
  if (typeof value !== 'string' || !/^\d{2}:\d{2}$/.test(value)) return null
  const [hour, minute] = value.split(':').map(Number)
  if (!Number.isInteger(hour) || !Number.isInteger(minute) || hour < 0 || hour > 23 || minute < 0 || minute > 59) return null
  return hour * 60 + minute
}
export function isValidLunchStart(start) {
  const s = parseClockMinutes(start)
  return s !== null && s >= LUNCH_OVERTIME_START_MINUTES && s < LUNCH_OVERTIME_END_MINUTES
}
export function isValidLunchWindow(start, end) {
  const s = parseClockMinutes(start)
  const e = parseClockMinutes(end)
  return s !== null && e !== null && s >= LUNCH_OVERTIME_START_MINUTES && e <= LUNCH_OVERTIME_END_MINUTES && e > s
}
export function lunchDurationMinutes(start, end) {
  return isValidLunchWindow(start, end) ? parseClockMinutes(end) - parseClockMinutes(start) : 0
}
export function lunchDisabledHours(role, startValue = null) {
  const disabled = [...clockRange(0, 11), ...clockRange(14, 23)]
  if (role === 'end') {
    const startMin = parseClockMinutes(startValue)
    if (startMin !== null && startMin >= 12 * 60 + 59 && startMin < LUNCH_OVERTIME_END_MINUTES) {
      disabled.push(12)
    }
  }
  return disabled
}
export function lunchDisabledMinutes(role, hour, startValue = null) {
  if (hour !== 12 && hour !== 13) return clockRange(0, 59)
  if (role === 'start') return hour === 13 ? clockRange(30, 59) : []
  const startMin = parseClockMinutes(startValue)
  const minEnd = startMin !== null && startMin >= LUNCH_OVERTIME_START_MINUTES && startMin < LUNCH_OVERTIME_END_MINUTES
    ? startMin + 1
    : LUNCH_OVERTIME_START_MINUTES + 1
  if (hour === 12) {
    const cutoff = Math.min(59, minEnd - 12 * 60 - 1)
    return cutoff >= 0 ? clockRange(0, cutoff) : []
  }
  const disabled = []
  for (let minute = 0; minute <= 59; minute++) {
    if (13 * 60 + minute < minEnd || minute > 30) disabled.push(minute)
  }
  return disabled
}
export function lunchDefaultPickerDate(role, startValue = null) {
  let targetMinutes = role === 'end' ? LUNCH_OVERTIME_END_MINUTES : LUNCH_OVERTIME_START_MINUTES
  if (role === 'end') {
    const startMin = parseClockMinutes(startValue)
    if (startMin !== null && startMin >= LUNCH_OVERTIME_START_MINUTES && startMin < LUNCH_OVERTIME_END_MINUTES) {
      targetMinutes = Math.min(LUNCH_OVERTIME_END_MINUTES, startMin + 30)
    }
  }
  if (!lunchPickerDateCache.has(targetMinutes)) {
    lunchPickerDateCache.set(targetMinutes, new Date(2000, 0, 1, Math.floor(targetMinutes / 60), targetMinutes % 60, 0))
  }
  return lunchPickerDateCache.get(targetMinutes)
}
export function durationLabel(minutes) { const n=Number(minutes)||0;return n<=60?`${n}分钟`:`${Math.floor(n/60)}小时${n%60?`${n%60}分钟`:''}` }
export function shiftReportDate(value,days) { const date=new Date(`${value}T12:00:00+08:00`);date.setUTCDate(date.getUTCDate()+days);return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Hong_Kong',year:'numeric',month:'2-digit',day:'2-digit'}).format(date) }
export function reportWeekday(value) {return value?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Hong_Kong',weekday:'long'}).format(new Date(`${value}T12:00:00+08:00`)):''}
export function rowTypes(row) {
  if(Array.isArray(row.display_metadata?.report_types))return [...new Set(row.display_metadata.report_types.map(value=>['管理工作::开发工作','非项目工作::开发工作'].includes(value)?'开发工作':value))]
  const type=String(row.display_metadata?.project_type||''),order=String(row.display_metadata?.order_no||'')
  const inferred={translation:'笔译项目',interpretation:'口译项目',annotation:'标注项目',recruitment:'招聘项目'}[type]||({TP:'笔译项目',IP:'口译项目',AP:'标注项目',RP:'招聘项目'}[order.split('-')[0]])
  return row.task_type==='开发工作'?['开发工作']:inferred?[inferred]:projectTypes.includes(row.task_type)?[row.task_type]:['非项目工作']
}
export function normalizeReportRow(row,{editable=false}={}) {
  const initializationLog=editable&&row.source_type==='project'&&row.display_metadata?.workflow_log_id&&String(row.progress_content||'').trim()==='Workflow initialized at reception stage.'
  const metadata={...(row.display_metadata||{}),_feedback_key:row.display_metadata?._feedback_key||row.id,report_types:rowTypes(row)}
  if (metadata.lunch_overtime) {
    if (metadata.lunch_start === '') metadata.lunch_start = null
    if (metadata.lunch_end === '') metadata.lunch_end = null
  }
  return {...row,progress_content:initializationLog?'':row.progress_content,display_metadata:metadata,duration_minutes:Number(row.duration_minutes)||0}
}
export function newReportRow() {return {source_type:'manual',source_id:null,task_type:'非项目工作',task_name:'',progress_content:'',result_content:'',duration_minutes:0,display_metadata:{report_types:[]}}}
export function reportClientName(row){return row?.display_metadata?.client_name||row?.display_metadata?.client_short_name||''}
export function applyReportProject(row,project){
  row.task_name=String(project.project_name||'').slice(0,255)
  Object.assign(row.display_metadata,{order_no:project.order_no,project_id:project.id,selected_project_type:project.project_type,selected_project_name:project.project_name})
  if(['笔译项目','口译项目','招聘项目','标注项目'].includes(project.project_type)){delete row.display_metadata.client_id;delete row.display_metadata.sub_client_id;Object.assign(row.display_metadata,{client_name:project.client_name||'',client_short_name:project.client_short_name||'',client_source:'project'})}
}
export function isEmptyReportRow(row) {
  if (row.source_type !== 'manual' || row.id || row.source_id || Number(row.duration_minutes)) return false
  if (row.task_type && row.task_type !== '非项目工作') return false
  if ([row.task_name, row.progress_content, row.result_content].some(value => String(value || '').trim())) return false
  const hasValue = value => {
    if (value == null || value === '') return false
    if (typeof value === 'string') return !!value.trim()
    if (Array.isArray(value)) return value.some(hasValue)
    if (typeof value === 'object') return Object.values(value).some(hasValue)
    return true
  }
  return !Object.entries(row.display_metadata || {}).some(([key, value]) => key !== '_feedback_key' && hasValue(value))
}
export function mergeAnnotationOperationRows(draft,server) {
  const identity=row=>row.display_metadata?._feedback_key||row.id||row.display_metadata?.personal_task_id
  const resource=row=>row.source_type==='system_event'&&row.display_metadata?.source==='resource_development'
  const serverResources=new Map(server.filter(resource).map(row=>[String(row.source_id),row]))
  const seenResources=new Set()
  const rows=[]
  for(const row of draft){
    if(!resource(row)){rows.push(row);continue}
    const key=String(row.source_id),fresh=serverResources.get(key)
    if(fresh&&!seenResources.has(key))rows.push({...row,...fresh,display_metadata:{...row.display_metadata,...fresh.display_metadata}})
    seenResources.add(key)
  }
  for(const [key,row] of serverResources)if(!seenResources.has(key)){rows.push(row);seenResources.add(key)}
  const keys=new Set(rows.flatMap(row=>[identity(row),row.id,row.display_metadata?.personal_task_id]).filter(Boolean))
  const externalSources=new Set(['consultation_handoff','technical_development','translation_project_creation','interpretation_project_creation','annotation_project_creation','recruitment_project_creation'])
  for(const row of server){const metadata=row.display_metadata||{},key=identity(row);if((metadata.operation_source==='annotation_daily_operation'||externalSources.has(metadata.source))&&key&&!keys.has(key)&&!keys.has(row.id)&&!keys.has(metadata.personal_task_id)){rows.push(row);[key,row.id,metadata.personal_task_id].filter(Boolean).forEach(value=>keys.add(value))}}
  return rows
}
export function requiresProjectIdentity(row) {return rowTypes(row).some(type=>['笔译项目','口译项目','招聘项目','标注项目'].includes(projectCategory(type)))}
export function updateRowTypes(row,types) {types=[...new Set(types)];row.display_metadata.report_types=types;row.task_type=[...new Set(types.map(type=>projectTypes.includes(type)?'项目工作':type.split('::')[0]))].join('、')||'非项目工作'}
export function hasReportRowFollowingContent(row) {
  if (!row) return false
  if (Number(row.duration_minutes) > 0) return true
  if ([row.task_name, row.progress_content, row.result_content].some(value => String(value || '').trim())) return true
  const metadata = row.display_metadata || {}
  const metadataKeys = ['order_no', 'client_name', 'client_short_name', 'quantity', 'quantity_unit', 'quantity_unit_other', 'estimated_duration', 'lunch_start', 'lunch_end']
  if (metadataKeys.some(key => metadata[key] != null && String(metadata[key]).trim() !== '')) return true
  return Array.isArray(metadata.vocabulary_clients) && metadata.vocabulary_clients.length > 0
}
export function clearReportRowTypeSelection(row) {
  updateRowTypes(row, [])
  const metadata = row.display_metadata || (row.display_metadata = {})
  for (const key of ['project_id', 'selected_project_type', 'selected_project_name', 'technical_task_id', 'technical_task_no', 'vocabulary_clients', 'custom_project_type', 'custom_work_types']) {
    delete metadata[key]
  }
}
export function shouldConfirmDevelopmentContentOverwrite(currentContent, incomingContent) {
  const current = String(currentContent || '').trim()
  const incoming = String(incomingContent || '').trim()
  return Boolean(current && incoming && current !== incoming)
}
export function isCurrentUserDevelopmentExecutor(row, { userId = '', userName = '' } = {}) {
  const normalizedId = String(userId || '').trim()
  const normalizedName = String(userName || '').trim()
  if (normalizedId) {
    if (row?.executor_id != null && String(row.executor_id) === normalizedId) return true
    if (Array.isArray(row?.executor_ids) && row.executor_ids.some(id => id != null && String(id) === normalizedId)) return true
    if (Array.isArray(row?.allocations) && row.allocations.some(item => item?.executor_id != null && String(item.executor_id) === normalizedId)) return true
    return false
  }
  if (normalizedName) {
    if (Array.isArray(row?.allocations) && row.allocations.some(item => String(item?.executor_name || '').trim() === normalizedName)) return true
    return String(row?.executor_name || '').split(/[、,，/]+/).map(item => item.trim()).filter(Boolean).includes(normalizedName)
  }
  return true
}
export function appendReportRows(rows,count=1) {const n=Number(count);if(!Number.isInteger(n)||n<1||n>100)throw new Error('新增行数须为1至100的整数');rows.push(...Array.from({length:n},newReportRow))}
export function blockReportImages(event) {
  const data=event.clipboardData||event.dataTransfer
  if([...Array.from(data?.items||[]),...Array.from(data?.files||[])].some(item=>item.type?.startsWith('image/'))||/screenshot:\/\/|data:image\//i.test(data?.getData('text/plain')||'')||/<img\b/i.test(data?.getData('text/html')||'')){event.preventDefault();event.stopPropagation();return true}
  return false
}
export function validQuantity(value) {return value===''||value==null||Number.isFinite(Number(value))&&Number(value)>=0}
