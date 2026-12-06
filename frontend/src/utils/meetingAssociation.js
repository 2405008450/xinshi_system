export function meetingAssociationItems(meeting={}) {
  const association=meeting.association||{},items=[]
  const projects=association.projects?.length?association.projects:association.project?[association.project]:[]
  projects.forEach((project,index)=>items.push({label:projects.length>1?`关联项目${index+1}`:'关联项目',value:[project.project_type,project.order_no,project.project_name,project.client_name||project.client_short_name].filter(Boolean).join(' · ')||'未命名项目'}))
  if(association.department_names?.length)items.push({label:'关联部门',value:association.department_names.join('、')})
  if(association.clients?.length)items.push({label:'关联客户',value:association.clients.map(client=>client.name||'未命名客户').join('、')})
  if(association.task_name)items.push({label:'开发任务名称',value:association.task_name})
  if(association.technical_task_id)items.push({label:'关联开发表单',value:association.technical_task_number||association.technical_task_id})
  else if(meeting.meeting_type==='开发会议')items.push({label:'关联开发表单',value:'未关联具体开发表单；开发任务名称为会议登记时填写的内容'})
  return items
}
export function meetingAssociationSummary(meeting) {
  const items=meetingAssociationItems(meeting).filter(item=>item.label!=='关联开发表单')
  return items.map(item=>`${item.label}：${item.value}`).join('；')||'未关联项目、客户、部门或开发任务'
}
