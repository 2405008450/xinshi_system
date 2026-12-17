import {newReportRow,updateRowTypes} from './workReportForm.js'

// 未绑定业务对象时只记录实际沟通。单聊没有对应的群聊渠道，保留沟通大类。
const conversationReportType = kind => kind === 'direct' ? '沟通与协作' : '沟通与协作::系统群聊沟通'

export function chatWorkReportPrompt(result,kind){
 if(result.technicalTask)return '是否将本开发会话的开发任务编号（订单号）、任务名称（项目名称）和具体任务自动带入工作报告？带入后可核对本次工作内容，也可选择空白填写。'
 if(result.project)return '是否将本会话的订单号、项目名称和客户名称自动带入工作报告？也可选择空白填写。'
 return `是否将会话名称填入“具体任务”，并将任务类型设为「${conversationReportType(kind).replace('::',' → ')}」？也可选择空白填写。`
}

export function chatWorkReportContext(result,title,fill=true,kind){
 if(!fill)return null
 if(result.technicalTask)return {technicalTask:result.technicalTask}
 const project=result.project
 if(project)return {id:project.id,type:project.type,name:project.name,orderNo:project.orderNo,clientName:project.clientName||''}
 const context={conversationName:title||'当前会话'}
 if(kind)context.chatKind=kind
 return context
}

export function conversationReportRow({conversationName,chatKind}){
 const row=newReportRow()
 updateRowTypes(row,[conversationReportType(chatKind)])
 row.progress_content=conversationName
 return row
}

export function technicalChatReportRow(task){
 const row=newReportRow()
 updateRowTypes(row,['开发工作'])
 row.task_name=Array.from(task.name||'').slice(0,255).join('')
 row.progress_content=Array.from(task.content||'').slice(0,10000).join('')
 Object.assign(row.display_metadata,{source:'technical_development',technical_task_id:task.id,technical_task_no:task.taskNo||'',order_no:task.taskNo||'',selected_project_name:task.name||''})
 return row
}
