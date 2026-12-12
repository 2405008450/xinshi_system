import {matchesSearch} from './searchMatching.js'
import {durationLabel} from './workReportForm.js'
import {formatBusinessDateTime} from './dateTime.js'

// 只检索报告实际内容，不将内部ID、截图引用、草稿版本等技术字段当作正文。
function textValues(value) {
  if(value==null)return []
  if(Array.isArray(value))return value.flatMap(textValues)
  if(typeof value==='object')return Object.entries(value).filter(([key])=>!key.startsWith('_')&&!/(^id$|_id$|_ids$|_key$|source$|revision)/i.test(key)).flatMap(([,child])=>textValues(child))
  if(typeof value==='boolean')return []
  return [String(value).replace(/screenshot:\/\/[^\s)]+/g,'').replaceAll('::',' / ')]
}
export function reportRowSearchText(row) {
  const metadata=row.display_metadata||{}
  return [...textValues({task_type:row.task_type,task_name:row.task_name,progress_content:row.progress_content,result_content:row.result_content,metadata}),`${row.duration_minutes||0}分钟`,durationLabel(row.duration_minutes),metadata.lunch_overtime?'中午加班':''].join(' ')
}
export function reportSummarySearchText(report={}) {
  const total=(report.items||[]).reduce((sum,row)=>sum+(Number(row.duration_minutes)||0),0)
  return [...textValues({name:report.user_name,date:report.report_date,shift:report.shift,work_time_leave:report.work_time_leave,note:report.supplemental_note,declaration:report.idle_declaration_text}),report.shift?.label||'未安排',report.finalized_at?formatBusinessDateTime(report.finalized_at):'',total,durationLabel(total),report.idle_minutes!=null?`休息时间 ${report.idle_minutes}分钟 ${report.idle_declaration_confirmed?'声明已确认':'声明未确认'}`:'',report.dinner?.eaten?`有用晚餐 ${report.dinner.start||''} ${report.dinner.end||''} ${report.dinner.minutes||0}分钟`:report.dinner?.eaten===false?'无用晚餐':'晚餐未记录',...(report.clock_sessions||[]).flatMap(session=>[session.check_in,session.check_out].filter(Boolean).map(formatBusinessDateTime))].join(' ')
}
export function matchesReportContent(row,keyword,report) {
  return matchesSearch(`${typeof report==='string'?report:report?reportSummarySearchText(report):''} ${reportRowSearchText(row)}`,keyword)
}
