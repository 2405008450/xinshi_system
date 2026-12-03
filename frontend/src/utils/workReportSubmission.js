import {formatBusinessDateTime} from './dateTime.js'
export function workReportSubmission(report={}){
 const count=report.status==='finalized'?(Number(report.submission_count)===2||report.amendment_used?2:1):0
 const times=Array.isArray(report.submission_times)&&report.submission_times.length?report.submission_times:count===2?[null,report.finalized_at]:count===1?[report.finalized_at]:[]
 return {count,label:['草稿','已提交一次','已提交两次'][count],type:count?'success':'info',
  entries:Array.from({length:count},(_,index)=>`第${index+1}次提交：${times[index]?formatBusinessDateTime(times[index]):'时间未记录'}`)}
}
