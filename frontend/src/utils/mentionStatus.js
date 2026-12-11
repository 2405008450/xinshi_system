export function mentionStatusNotes(online, workState, loading = false) {
  const warnings=[]
  if(online===false)warnings.push('电脑端离线')
  if(workState==='off_hours')warnings.push('非当前班次')
  if(workState==='unscheduled')warnings.push('未排班')
  if(workState==='on_leave')warnings.push('请假中')
  const unknown=[]
  if(online==null)unknown.push(loading?'电脑状态检测中':'电脑状态未知')
  if(!workState||workState==='unknown')unknown.push(loading?'班次检测中':'班次状态暂不可用')
  return {warning:warnings.join('、'),unknown:unknown.join('、'),notice:workState==='lunch_break'?'当班 · 午休中':''}
}
