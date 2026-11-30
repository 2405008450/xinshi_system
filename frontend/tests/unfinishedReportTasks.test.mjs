import test from 'node:test'
import assert from 'node:assert/strict'
import {copyToUnfinishedTask,normalizeUnfinishedTask,unfinishedDurationOptions} from '../src/utils/unfinishedReportTasks.js'
test('只复制五个业务字段，不带实际用量、耗时、午间声明或父子级',()=>{
 const source={id:'old',source_type:'manual',task_type:'项目工作',task_name:'原项目',progress_content:'原具体任务',duration_minutes:90,result_content:'成果',display_metadata:{report_types:['笔译项目'],order_no:'TP-001',project_id:'project',client_name:'客户甲',quantity:10,quantity_unit:'页',estimated_duration:'20小时以上',lunch_overtime:true,parent_item_key:'parent',_feedback_key:'old'}}
 const before=JSON.stringify(source),copy=copyToUnfinishedTask(source)
 assert.deepEqual(copy.display_metadata.report_types,['笔译项目'])
 assert.equal(copy.task_name,'原项目');assert.equal(copy.progress_content,'原具体任务')
 assert.equal(copy.display_metadata.order_no,'TP-001');assert.equal(copy.display_metadata.client_name,'客户甲')
 for(const key of ['quantity','quantity_unit','estimated_duration','lunch_overtime','parent_item_key','_feedback_key'])assert.equal(copy.display_metadata[key],undefined)
 assert.equal(copy.duration_minutes,0);assert.equal(copy.id,undefined)
 copy.display_metadata.report_types.push('其他项目');assert.equal(JSON.stringify(source),before)
 assert.equal(normalizeUnfinishedTask({...source,display_metadata:{...source.display_metadata,estimated_duration:'10-30分钟'}}).display_metadata.estimated_duration,'10-30分钟')
 assert.equal(unfinishedDurationOptions.length,11)
})
