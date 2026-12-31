export function meetingPeople(meeting){
 const people=new Map((meeting.participants||[]).map(person=>[person.user_id,{...person}]))
 if(meeting.organizer_id)people.set(meeting.organizer_id,{...people.get(meeting.organizer_id),user_id:meeting.organizer_id,name:meeting.organizer_name,is_organizer:true})
 return [...people.values()]
}
export function meetingReportTimes(meeting){
 const lifecycle=meeting.association?.lifecycle
 const ended=meeting.status==='ended'?lifecycle?.updated_at:null
 return {
  start:meeting.actual_start_at||meeting.status_started_at||meeting.start_at,
  end:meeting.actual_end_at||ended||meeting.end_at
 }
}
function share(minutes,count,index){
 return Math.max(1,Math.floor(minutes/count)+(index<minutes%count?1:0))
}
export function refreshMeetingMinutes(rows,minutes){
 if(!minutes)return
 for(const row of rows){
  if(!row.manualMinutes)row.minutes=share(minutes,rows.length,row.agenda_index)
 }
}
export function initialMeetingAllocations(meeting,ids,minutes){
 const agendas=meeting.agendas?.length?meeting.agendas:[{content:'会议整体',same_people:true,user_ids:ids}]
 return agendas.map((agenda,index)=>({agenda_index:index,content:agenda.content,minutes:share(minutes,agendas.length,index),user_ids:ids.filter(id=>id===meeting.organizer_id||agenda.same_people!==false||agenda.user_ids?.includes(id)),user_minutes:{}}))
}
export const agendaPersonMinutes=(row,id)=>row.user_minutes[id]??row.minutes
export const meetingPersonMinutes=(rows,id)=>rows.reduce((sum,row)=>sum+(row.user_ids.includes(id)?Number(agendaPersonMinutes(row,id)||0):0),0)
export function meetingAllocationError(rows,ids,minutes){
 if(!Number.isFinite(minutes)||minutes<1)return '请先填写有效的实际起止时间'
 for(const row of rows){
  if(!row.user_ids.length)return `请选择第${row.agenda_index+1}项议程的参与人员`
  for(const id of row.user_ids){const value=agendaPersonMinutes(row,id);if(!ids.includes(id)||!Number.isInteger(value)||value<1||value>1440)return '议程人员须在实际参会名单内，分钟数须为1至1440的整数'}
 }
 for(const id of ids){
  const total=meetingPersonMinutes(rows,id)
  if(total<1)return '每名实际参会人员（含召开人）须分配议程工时'
  if(total>1440)return '每人议程工时合计不能超过1440分钟'
 }
 return ''
}
export const meetingAllocationPayload=rows=>rows.map(row=>({agenda_index:row.agenda_index,user_ids:[...row.user_ids],minutes:row.minutes,user_minutes:Object.fromEntries(row.user_ids.filter(id=>row.user_minutes[id]!=null).map(id=>[id,row.user_minutes[id]]))}))
