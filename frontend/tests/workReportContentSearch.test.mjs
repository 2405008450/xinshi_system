import test from 'node:test'
import assert from 'node:assert/strict'
import {matchesReportContent} from '../src/utils/workReportContentSearch.js'
const row={task_type:'项目工作',task_name:'翻译合同',progress_content:'核对交付文件',result_content:'已回传客户',duration_minutes:90,display_metadata:{report_types:['项目工作::笔译项目'],order_no:'TP-001',client_name:'演示客户',quantity:25,quantity_unit:'页',estimated_duration:'3-5小时',_feedback_key:'private-id'}}
test('报告任务的全部正文、类型、客户、工作量、单位、耗时及未完成预计耗时均可跨字段搜索',()=>{
 for(const keyword of ['交付 回传','演示客户 25 页','笔译项目 TP-001','1小时30分钟','3-5小时','合同 客户'])assert.equal(matchesReportContent(row,keyword),true,keyword)
 assert.equal(matchesReportContent(row,'private-id'),false)
 assert.equal(matchesReportContent(row,'合同 不存在'),false)
 assert.equal(matchesReportContent(row,'tp-001'),true)
})
test('共享报告信息可搜索，数字和字面符号按原文匹配，空查询恢复完整结果',()=>{
 const report={user_name:'演示人员',report_date:'2026-12-11',supplemental_note:'待补合同附件',idle_minutes:20,shift:{label:'早班'},dinner:{eaten:true,start:'18:00',end:'18:20',minutes:20},items:[row]}
 for(const keyword of ['人员 附件','早班 2026-12-11','空闲时间 20分钟','晚餐 18:20'])assert.equal(matchesReportContent(row,keyword,report),true,keyword)
 assert.equal(matchesReportContent({...row,progress_content:'复核100% _资料'},'100% _资料'),true)
 assert.equal(matchesReportContent(row,''),true)
})
