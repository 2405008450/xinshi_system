import test from 'node:test'
import assert from 'node:assert/strict'
import {meetingAssociationItems,meetingAssociationSummary} from '../src/utils/meetingAssociation.js'
test('开发会议区分填写的任务名称与实际关联的开发表单',()=>{
 const meeting={meeting_type:'开发会议',association:{task_name:'多个',meeting_no:'MT-261204-001',lifecycle:{status:'ended'}}}
 assert.equal(meetingAssociationSummary(meeting),'开发任务名称：多个')
 assert.match(meetingAssociationItems(meeting)[1].value,/未关联具体开发表单/)
 meeting.association.technical_task_id='task-id';meeting.association.technical_task_number='DEV-001'
 assert.equal(meetingAssociationItems(meeting)[1].value,'DEV-001')
})
test('项目、客户及部门分别标明归属，内部会议编号和生命周期不作为业务关联显示',()=>{
 const meeting={association:{project:{project_type:'笔译项目',order_no:'TP-001',project_name:'测试项目'},clients:[{name:'客户甲'},{name:'客户乙'}],department_names:['IT部','行政与财务部'],meeting_no:'MT-001',lifecycle:{status:'pending'}}}
 const rows=meetingAssociationItems(meeting)
 assert.deepEqual(rows.map(row=>row.label),['关联项目','关联部门','关联客户'])
 assert.equal(rows[0].value,'笔译项目 · TP-001 · 测试项目')
 assert.equal(rows[2].value,'客户甲、客户乙')
 assert.equal(meetingAssociationSummary({}),'未关联项目、客户、部门或开发任务')
})
test('多项目会议逐项展示订单、名称和客户，不重复首项兼容快照',()=>{
 const projects=[{id:'a',project_type:'笔译项目',order_no:'TP-001',project_name:'项目甲',client_name:'客户甲'},{id:'b',project_type:'标注项目',order_no:'AP-002',project_name:'项目乙',client_short_name:'客户乙'}]
 const items=meetingAssociationItems({association:{projects,project:projects[0]}})
 assert.equal(items.length,2)
 assert.equal(items[0].label,'关联项目1')
 assert.equal(items[1].value,'标注项目 · AP-002 · 项目乙 · 客户乙')
})
