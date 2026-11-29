export const projectTypes = ['笔译项目','口译项目','招聘项目','标注项目','配音项目','字幕项目','公证项目','认证项目','新咨询对接','开发任务','其他项目']
export function reportBusinessDate(value=new Date()) {const date=value instanceof Date?value:new Date(value);if(Number.isNaN(date.getTime()))return '';return new Date(date.getTime()+60*60*1000).toISOString().slice(0,10)}
export const defaultWorkCategories = {
  项目工作: projectTypes,
  非项目工作: ['接待客户','研究工作','开发工作','技术支持','行政工作','人事工作','词汇整理'],
  财务工作: ['客户对账','资源对账','供应商对账','其他对账'],
  外勤工作: ['拜访客户','口译现场','投标','陪标','行政类','银行类','供应商走访','项目现场服务','招聘外勤','展会与会议','文件与物资交接'],
  管理工作: ['查看工作报告','分析数据','开发工作'],
  会议: ['项目会议','管理会议','部门会议','客户会议','开发会议','其他会议'],
  培训工作: ['培训会议','AI知识培训','客户部培训','标注项目培训','笔译项目培训','口译项目培训','招聘项目培训','资源开拓培训','HR工作培训','排版培训','专检培训']
}
export function categoryValue(parent,name) {return parent==='项目工作'&&projectTypes.includes(name)?name:`${parent}::${name}`}
export function workTypeLabel(value) {
  if (!value || typeof value !== 'string') return ''
  if (!value.includes('::')) return value
  const [parent, name] = value.split('::')
  if (name === '__custom__') return `${parent} · 其他（自定义）`
  return `${name}（${parent}）`
}
export function buildPreferredWorkTypeOptions(categories=defaultWorkCategories,rows=[],preferredTypes=[]) {
  const groups=Object.fromEntries(Object.entries({...defaultWorkCategories,...categories}).map(([parent,names])=>[parent,[...names]]))
  const valid=new Set()
  for(const [parent,names] of Object.entries(groups))for(const name of names)valid.add(categoryValue(parent,name))
  const ordered=[]
  const seen=new Set()
  const add=value=>{if(!value||seen.has(value))return;seen.add(value);ordered.push({value,label:workTypeLabel(value)})}
  for(const value of preferredTypes||[])if(valid.has(value))add(value)
  for(const row of rows||[])for(const value of rowTypes(row))add(value)
  return ordered
}
export function buildWorkTypeOptions(categories=defaultWorkCategories,rows=[]) {
  const groups=Object.fromEntries(Object.entries({...defaultWorkCategories,...categories}).map(([parent,names])=>[parent,[...names]]))
  for(const row of rows)for(const value of rowTypes(row))if(value.includes('::')){const [parent,name]=value.split('::');if(name!=='__custom__'){groups[parent]||=[];if(!groups[parent].includes(name))groups[parent].push(name)}}
  return Object.entries(groups).map(([parent,names])=>({value:parent,label:parent,children:[...names.map(name=>({value:categoryValue(parent,name),label:name})),...(parent!=='项目工作'?[{value:`${parent}::__custom__`,label:'其他（自定义）'}]:[]),...(rows.some(row=>rowTypes(row).includes(parent))?[{value:parent,label:parent}]:[])]}))
}
export const workTypeOptions = buildWorkTypeOptions()
export const durationOptions = Array.from({length:288},(_,i)=>(i+1)*5)
export function durationLabel(minutes) { const n=Number(minutes)||0;return n<=60?`${n}分钟`:`${Math.floor(n/60)}小时${n%60?`${n%60}分钟`:''}` }
export function shiftReportDate(value,days) { const date=new Date(`${value}T12:00:00+08:00`);date.setUTCDate(date.getUTCDate()+days);return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Hong_Kong',year:'numeric',month:'2-digit',day:'2-digit'}).format(date) }
export function reportWeekday(value) {return value?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Hong_Kong',weekday:'long'}).format(new Date(`${value}T12:00:00+08:00`)):''}
export function rowTypes(row) {
  if(Array.isArray(row.display_metadata?.report_types))return [...row.display_metadata.report_types]
  const type=String(row.display_metadata?.project_type||''),order=String(row.display_metadata?.order_no||'')
  const inferred={translation:'笔译项目',interpretation:'口译项目',annotation:'标注项目',recruitment:'招聘项目'}[type]||({TP:'笔译项目',IP:'口译项目',AP:'标注项目',RP:'招聘项目'}[order.split('-')[0]])
  return inferred?[inferred]:projectTypes.includes(row.task_type)?[row.task_type]:['非项目工作']
}
export function normalizeReportRow(row,{editable=false}={}) {
  const initializationLog=editable&&row.source_type==='project'&&row.display_metadata?.workflow_log_id&&String(row.progress_content||'').trim()==='Workflow initialized at reception stage.'
  return {...row,progress_content:initializationLog?'':row.progress_content,display_metadata:{...(row.display_metadata||{}),_feedback_key:row.display_metadata?._feedback_key||row.id,report_types:rowTypes(row)},duration_minutes:Number(row.duration_minutes)||0}
}
export function newReportRow() {return {source_type:'manual',source_id:null,task_type:'非项目工作',task_name:'',progress_content:'',result_content:'',duration_minutes:0,display_metadata:{report_types:[]}}}
export function reportClientName(row){return row?.display_metadata?.client_name||row?.display_metadata?.client_short_name||''}
export function applyReportProject(row,project){
  row.task_name=String(project.project_name||'').slice(0,255)
  delete row.display_metadata.client_id
  Object.assign(row.display_metadata,{order_no:project.order_no,project_id:project.id,selected_project_type:project.project_type,selected_project_name:project.project_name,client_name:project.client_name||'',client_short_name:project.client_short_name||''})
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
  const rows=[...draft],keys=new Set(rows.map(row=>row.display_metadata?.personal_task_id).filter(Boolean))
  for(const row of server){const metadata=row.display_metadata||{};if(metadata.operation_source==='annotation_daily_operation'&&metadata.personal_task_id&&!keys.has(metadata.personal_task_id)){rows.push(row);keys.add(metadata.personal_task_id)}}
  return rows
}
export function requiresProjectIdentity(row) {return rowTypes(row).some(type=>!['非项目工作','外勤工作','财务工作','会议'].includes(type.split('::')[0])&&type!=='培训工作::培训会议')}
export function updateRowTypes(row,types) {types=[...new Set(types)];row.display_metadata.report_types=types;row.task_type=[...new Set(types.map(type=>projectTypes.includes(type)?'项目工作':type.split('::')[0]))].join('、')||'非项目工作'}
export function appendReportRows(rows,count=1) {const n=Number(count);if(!Number.isInteger(n)||n<1||n>100)throw new Error('新增行数须为1至100的整数');rows.push(...Array.from({length:n},newReportRow))}
export function blockReportImages(event) {
  const data=event.clipboardData||event.dataTransfer
  if([...Array.from(data?.items||[]),...Array.from(data?.files||[])].some(item=>item.type?.startsWith('image/'))||/screenshot:\/\/|data:image\//i.test(data?.getData('text/plain')||'')||/<img\b/i.test(data?.getData('text/html')||'')){event.preventDefault();event.stopPropagation();return true}
  return false
}
export function validQuantity(value) {return value===''||value==null||Number.isFinite(Number(value))&&Number(value)>=0}
