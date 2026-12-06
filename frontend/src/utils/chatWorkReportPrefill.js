import {newReportRow,updateRowTypes} from './workReportForm.js'

export function chatWorkReportPrompt(result){
 if(result.technicalTask)return '是否将本开发会话的开发任务编号（订单号）、任务名称（项目名称）和具体任务自动带入工作报告？带入后可核对本次工作内容，也可选择空白填写。'
 return result.project?'是否将本会话的订单号、项目名称和客户名称自动带入工作报告？也可选择空白填写。':'是否将本会话名称自动填入工作报告的“具体任务”？也可选择空白填写。'
}

export function chatWorkReportContext(result,title,fill=true){
 if(!fill)return null
 if(result.technicalTask)return {technicalTask:result.technicalTask}
 const project=result.project
 return project?{id:project.id,type:project.type,name:project.name,orderNo:project.orderNo,clientName:project.clientName||''}:{conversationName:title||'当前会话'}
}

export function technicalChatReportRow(task){
 const row=newReportRow()
 updateRowTypes(row,['开发工作'])
 row.task_name=Array.from(task.name||'').slice(0,255).join('')
 row.progress_content=Array.from(task.content||'').slice(0,10000).join('')
 Object.assign(row.display_metadata,{source:'technical_development',technical_task_id:task.id,technical_task_no:task.taskNo||'',order_no:task.taskNo||'',selected_project_name:task.name||''})
 return row
}
