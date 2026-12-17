import test from 'node:test'
import assert from 'node:assert/strict'
import {chatWorkReportPrompt,chatWorkReportContext,conversationReportRow,technicalChatReportRow} from '../src/utils/chatWorkReportPrefill.js'
import { defaultWorkCategories, requiresProjectIdentity } from '../src/utils/workReportForm.js'
import { flattenReportTypes, reportTypeSelectionError } from '../src/utils/reportTypeCatalog.js'
const task={id:'task-1',taskNo:'DT-261109-001',name:'信实内部管理系统开发',content:'实现权限校验和接口联调'}
test('开发会话提示带入编号、名称和具体任务；空白填写不带入任何字段',()=>{
 const result={project:null,technicalTask:task}
 assert.match(chatWorkReportPrompt(result),/开发任务编号（订单号）、任务名称（项目名称）和具体任务/)
 assert.deepEqual(chatWorkReportContext(result,'任意会话标题'),{technicalTask:task})
 assert.equal(chatWorkReportContext(result,'任意会话标题',false),null)
 const row=technicalChatReportRow(task)
 assert.deepEqual(row.display_metadata.report_types,['开发工作'])
 assert.equal(row.display_metadata.order_no,task.taskNo)
 assert.equal(row.display_metadata.technical_task_id,task.id)
 assert.equal(row.task_name,task.name)
 assert.equal(row.progress_content,task.content)
 assert.equal(row.duration_minutes,0)
 assert.equal(row.display_metadata.project_id,undefined)
})
test('未关联任务的技术群和普通讨论使用当前群聊分类，不从 DT 标题猜项目',()=>{
 const result={project:null}
 assert.deepEqual(chatWorkReportContext(result,'DT-伪造标题'),{conversationName:'DT-伪造标题'})
 assert.match(chatWorkReportPrompt(result,'discussion'), /沟通与协作 → 系统群聊沟通/)
 for(const title of ['技术/开发沟通','DT-伪造标题','内部管理群']){
  const context=chatWorkReportContext(result,title,true,'discussion')
  const row=conversationReportRow(context)
  assert.equal(row.task_type,'沟通与协作')
  assert.deepEqual(row.display_metadata.report_types,['沟通与协作::系统群聊沟通'])
  assert.ok(flattenReportTypes(defaultWorkCategories).some(option=>option.value===row.display_metadata.report_types[0]))
  assert.equal(reportTypeSelectionError(row.display_metadata.report_types),'')
  assert.equal(row.progress_content,title)
  assert.equal(row.task_name,'')
  assert.equal(row.duration_minutes,0)
  assert.equal(requiresProjectIdentity(row),false)
  assert.equal(row.display_metadata.project_id,undefined)
  assert.equal(chatWorkReportContext(result,title,false,'discussion'),null)
 }
})
test('单聊不归入群聊，既有项目会话规则保持',()=>{
 const direct=conversationReportRow(chatWorkReportContext({project:null},'同事',true,'direct'))
 assert.deepEqual(direct.display_metadata.report_types,['沟通与协作'])
 assert.equal(requiresProjectIdentity(direct),false)
 const project={id:'p',type:'translation',name:'笔译项目',orderNo:'TP-001',clientName:'客户'}
 assert.deepEqual(chatWorkReportContext({project},''),project)
})
test('保留完整任务名称快照，具体任务按报告上限处理而不超过保存限制',()=>{
 const row=technicalChatReportRow({...task,name:'名'.repeat(300),content:'工'.repeat(10001)})
 assert.equal(row.task_name.length,255)
 assert.equal(row.display_metadata.selected_project_name.length,300)
 assert.equal(row.progress_content.length,10000)
})
