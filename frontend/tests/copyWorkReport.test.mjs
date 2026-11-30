import test from 'node:test'
import assert from 'node:assert/strict'
import {appendCopiedReportRows} from '../src/utils/copyWorkReport.js'

test('复制追加且保留今日内容，新建标识、继承层级、不复制系统及旧确认',()=>{
 const task=(name,key,extra={})=>({id:key,source_type:'manual',source_id:'old',task_type:'非项目工作',task_name:'',progress_content:name,duration_minutes:15,display_metadata:{report_types:['非项目工作::行政工作'],quantity:1,quantity_unit:'次',_feedback_key:key,...extra}})
 const today=[task('今日已有','today')]
 const old=[task('昨日主行','old',{client_name:'客户甲',client_id:'customer',personal_task_id:'personal',lunch_overtime:true,lunch_overtime_confirmed:true}),task('昨日子行','child',{parent_item_key:'old'}),{...task('系统记录','system'),source_type:'system_event'}]
 const original=JSON.stringify([today,old])
 const result=appendCopiedReportRows(today,old)
 assert.equal(result.count,2);assert.equal(result.rows.length,3)
 assert.equal(result.rows[0].progress_content,'今日已有')
 const root=result.rows[1],child=result.rows[2]
 assert.notEqual(root.display_metadata._feedback_key,'old')
 assert.equal(child.display_metadata.parent_item_key,root.display_metadata._feedback_key)
 assert.equal(root.id,undefined);assert.equal(root.source_id,null)
 assert.equal(root.display_metadata.client_name,'客户甲')
 assert.equal(root.display_metadata.personal_task_id,undefined)
 assert.equal(root.display_metadata.lunch_overtime_confirmed,undefined)
 assert.equal(JSON.stringify([today,old]),original)
 assert.equal(appendCopiedReportRows(result.rows,old).rows.length,5)
})
