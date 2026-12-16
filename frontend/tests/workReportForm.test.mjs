import test from 'node:test'
import assert from 'node:assert/strict'
import {durationOptions,durationLabel,normalizeReportRow,rowTypes,updateRowTypes,shiftReportDate,reportWeekday,validQuantity,buildWorkTypeOptions,appendReportRows,requiresProjectIdentity,blockReportImages} from '../src/utils/workReportForm.js'
import {layoutTaskContent,layoutTaskExtra} from '../src/utils/layoutReportTasks.js'
import {mergeAnnotationOperationRows} from '../src/utils/workReportForm.js'
import {isEmptyReportRow,newReportRow} from '../src/utils/workReportForm.js'
import {applyReportProject,reportClientName,hasReportRowFollowingContent,clearReportRowTypeSelection,shouldConfirmDevelopmentContentOverwrite,isCurrentUserDevelopmentExecutor,parseClockMinutes,isValidLunchStart,isValidLunchWindow,lunchDurationMinutes,lunchDisabledHours,lunchDisabledMinutes,lunchDefaultPickerDate} from '../src/utils/workReportForm.js'
import {appendChildRows,syncReportChildren} from '../src/utils/workReportHierarchy.js'

test('选择项目同步客户名，子行继承，换项目清除旧客户，旧记录兼容简称',()=>{
 const row=newReportRow(),rows=[row]
 applyReportProject(row,{id:'p1',order_no:'TP-001',project_name:'项目一',project_type:'笔译项目',client_name:'客户全称',client_short_name:'简称'})
 assert.equal(reportClientName(row),'客户全称')
 const [child]=appendChildRows(rows,row)
 assert.equal(reportClientName(child),'客户全称')
 assert.equal(JSON.parse(JSON.stringify(row)).display_metadata.client_name,'客户全称')
 applyReportProject(row,{id:'p2',order_no:'AP-002',project_name:'无客户项目',project_type:'标注项目'})
 syncReportChildren(rows)
 assert.equal(reportClientName(row),'')
 assert.equal(reportClientName(child),'')
 assert.equal(reportClientName({display_metadata:{client_short_name:'旧客户简称'}}),'旧客户简称')
})
test('只忽略新增的未填写空白行，不丢弃已填写、已保存、下级或中午工作行',()=>{
 const empty=newReportRow()
 empty.display_metadata._feedback_key='new'
 empty.display_metadata.custom_work_types={}
 assert.equal(isEmptyReportRow(empty),true)
 for(const patch of [{progress_content:'任务'}, {task_name:'项目'}, {duration_minutes:10}, {id:'saved'}, {source_id:'source'}, {source_type:'system_event'}]){
  assert.equal(isEmptyReportRow({...empty,...patch}),false)
 }
 for(const extra of [{report_types:['笔译项目']},{quantity:0},{quantity_unit:'页'},{parent_item_key:'parent'},{lunch_overtime:true},{order_no:'TP-001'},{project_id:'project'}]){
  assert.equal(isEmptyReportRow({...empty,display_metadata:{...empty.display_metadata,...extra}}),false)
 }
})

test('财务工作有四种对账分类，独立填写免订单，混选项目仍须订单',()=>{
 const group=buildWorkTypeOptions().find(row=>row.value==='财务工作')
 for(const name of ['客户对账','资源对账','供应商对账','其他对账']){
  assert.ok(group.children.some(row=>row.value===`财务工作::${name}`))
  const row={display_metadata:{report_types:[`财务工作::${name}`]}}
  assert.equal(requiresProjectIdentity(row),false)
  assert.equal(requiresProjectIdentity({display_metadata:{report_types:[...row.display_metadata.report_types,'笔译项目']}}),true)
 }
})

test('旧草稿补入项目、新咨询和开发入口已保存记录，不覆盖人工修改或重复追加',()=>{
 const manual={progress_content:'主页面任务'}
 for(const source of ['consultation_handoff','technical_development','translation_project_creation','interpretation_project_creation','annotation_project_creation','recruitment_project_creation']){
  const saved={id:'saved',progress_content:'项目端任务',display_metadata:{source,_feedback_key:'capture'}}
  const edited={...saved,progress_content:'主页面修改',id:undefined}
  assert.deepEqual(mergeAnnotationOperationRows([manual],[saved,saved]),[manual,saved])
  assert.deepEqual(mergeAnnotationOperationRows([edited],[saved]),[edited])
 }
 assert.deepEqual(mergeAnnotationOperationRows([manual],[{id:'old-manual',progress_content:'已删除普通行'}]),[manual])
})
test('旧报告草稿补入标注操作，保留用户修改且不重复',()=>{
 const server={progress_content:'检查样本',display_metadata:{operation_source:'annotation_daily_operation',personal_task_id:'operation-1'}}
 const edited={...server,progress_content:'用户修改后的具体操作'}
 const manual={progress_content:'手动任务'}
 assert.deepEqual(mergeAnnotationOperationRows([manual],[server]),[manual,server])
 assert.deepEqual(mergeAnnotationOperationRows([edited],[server]),[edited])
 assert.deepEqual(mergeAnnotationOperationRows([manual],[server,server]),[manual,server])
})

test('编辑报告清除自动初始化文案，保留人工内容及只读报告',()=>{
 const row={source_type:'project',progress_content:'Workflow initialized at reception stage.',result_content:'原始备注',display_metadata:{workflow_log_id:'log-1'}}
 assert.equal(normalizeReportRow(row,{editable:true}).progress_content,'')
 assert.equal(normalizeReportRow(row).progress_content,row.progress_content)
 assert.equal(normalizeReportRow({...row,progress_content:'核对了项目文件'},{editable:true}).progress_content,'核对了项目文件')
 assert.equal(normalizeReportRow({...row,source_type:'manual'},{editable:true}).progress_content,row.progress_content)
 assert.equal(normalizeReportRow({...row,source_type:'system_event'},{editable:true}).progress_content,row.progress_content)
 assert.equal(normalizeReportRow(row,{editable:true}).result_content,'原始备注')
 assert.equal(row.progress_content,'Workflow initialized at reception stage.')
})

test('自定义一级分类保留内容，固定任务多选不丢失自由文字',()=>{
 const options=buildWorkTypeOptions({'质量工作':['核对术语']})
 assert.equal(options.find(option=>option.value==='质量工作').children[0].value,'质量工作::核对术语')
 const choices=['专检','排版'],extra='另行核对客户要求；保留原换行\n及其他内容'
 const content=layoutTaskContent(choices,extra)
 assert.equal(layoutTaskExtra(content,choices),extra)
 assert.equal(layoutTaskContent([],layoutTaskExtra(content,choices)),extra)
 assert.equal(layoutTaskExtra('原有人工填写内容',choices),'原有人工填写内容')
 assert.equal(layoutTaskExtra('专检',['专检']),'')
})
test('耗时全程按5分钟递进，跨小时及历史值显示准确分钟数',()=>{
 assert.deepEqual(durationOptions.slice(0,8),[5,10,15,20,25,30,35,40]);assert.equal(durationOptions.at(-1),1440)
 assert.ok(durationOptions.every((value,index)=>value===(index+1)*5))
 assert.equal(durationLabel(60),'60分钟');assert.equal(durationLabel(65),'1小时5分钟');assert.equal(durationLabel(75),'1小时15分钟')
 assert.equal(durationLabel(66),'1小时6分钟');assert.equal(durationLabel(120),'2小时')
})
test('多种项目类型、工作量和旧来源信息可同时保留',()=>{
 const row=normalizeReportRow({source_type:'manual',task_type:'旧类型',duration_minutes:20,display_metadata:{order_no:'AP-001',quantity:1.5,quantity_unit:'页'}})
 assert.deepEqual(rowTypes(row),['标注项目']);updateRowTypes(row,['标注项目','笔译项目','非项目工作'])
 assert.equal(row.task_type,'项目工作、非项目工作');assert.equal(row.display_metadata.quantity,1.5);assert.equal(row.display_metadata.order_no,'AP-001')
})
test('日期和星期固定UTC+8，跨月跨年正确',()=>{
 assert.equal(shiftReportDate('2026-12-31',1),'2027-01-01');assert.equal(shiftReportDate('2026-03-01',-1),'2026-02-28');assert.equal(reportWeekday('2026-10-24'),'星期六')
})
test('工作量支持小数和空值，拒绝负数非数字',()=>{for(const n of ['',null,0,'1.25'])assert.equal(validQuantity(n),true);for(const n of ['x',-1,Infinity])assert.equal(validQuantity(n),false)})

test('工作分类保留层级，非项目、外勤及财务工作免填订单和项目名称',()=>{
 const options=buildWorkTypeOptions();assert.equal(options.length,17);for(const name of ['项目工作','财务工作','外勤工作','管理工作','开发工作','会议','培训工作','行政与后勤','客户与销售','技术支持'])assert.ok(options.some(option=>option.label===name));assert.ok(!options.some(option=>option.label==='非项目工作'))
 for(const types of [['非项目工作'],['非项目工作::接待客户'],['外勤工作::拜访客户'],['财务工作::客户对账']])assert.equal(requiresProjectIdentity({display_metadata:{report_types:types}}),false)
 for(const types of [['笔译项目'],['口译项目'],['招聘项目'],['标注项目'],['非项目工作::接待客户','标注项目']])assert.equal(requiresProjectIdentity({display_metadata:{report_types:types}}),true)
 for(const type of ['管理工作::分析数据','培训工作::AI知识培训','开发工作','配音项目','字幕项目','公证项目','认证项目','其他项目','新咨询对接','开发任务','自定义工作::测试'])assert.equal(requiresProjectIdentity({display_metadata:{report_types:[type]}}),false)
 const row={display_metadata:{}};updateRowTypes(row,['外勤工作::拜访客户','管理工作::分析数据']);assert.equal(row.task_type,'外勤工作、管理工作')
})

test('批量加行校验数量且各行独立',()=>{
 const rows=[];appendReportRows(rows,3);assert.equal(rows.length,3);rows[0].display_metadata.quantity=1;assert.equal(rows[1].display_metadata.quantity,undefined)
 for(const count of [0,-1,1.5,101,null])assert.throws(()=>appendReportRows(rows,count));assert.equal(rows.length,3)
})

test('非项目等分类的其他选项不会与自定义占位重复',()=>{
 const options=buildWorkTypeOptions(undefined,[{display_metadata:{report_types:['非项目工作::__custom__']}}])
 for(const parent of ['行政与后勤','外勤工作','管理工作','培训工作']){
  const children=options.find(option=>option.value===parent).children
  assert.equal(children.filter(option=>option.value===`${parent}::__custom__`).length,1)
  assert.equal(children.find(option=>option.value===`${parent}::__custom__`).label,'其他（自定义）')
 }
})

test('阻止图片与截图引用，保留Excel文字粘贴',()=>{
 for(const [files,text,html,blocked] of [[[{type:'image/png'}],'','',true],[[],'screenshot://abc','',true],[[],'','<img src="x">',true],[[],'A\tB\nC\tD','<table></table>',false]]){
  let prevented=false;const event={clipboardData:{files,getData:type=>type==='text/plain'?text:html},preventDefault(){prevented=true},stopPropagation(){}}
  assert.equal(blockReportImages(event),blocked);assert.equal(prevented,blocked)
 }
})

test('开发工作为一级且无需订单，历史二级别名回显为一级',()=>{
 const options=buildWorkTypeOptions({管理工作:['开发工作','分析数据']})
 assert.deepEqual(options.find(row=>row.value==='开发工作'),{value:'开发工作',label:'开发工作'})
 assert.ok(!options.find(row=>row.value==='管理工作').children.some(row=>row.label==='开发工作'))
 assert.deepEqual(rowTypes({display_metadata:{report_types:['管理工作::开发工作']}}),['开发工作'])
 assert.equal(requiresProjectIdentity({display_metadata:{report_types:['开发工作']}}),false)
})

test('旧草稿补齐并刷新资源开拓系统行，不覆盖其他手填任务且不重复',()=>{
 const manual={source_type:'manual',progress_content:'尚未同步的手填任务'}
 const server={id:'db-row',source_id:'resource-day',source_type:'system_event',duration_minutes:80,progress_content:'最新完成说明',display_metadata:{source:'resource_development'}}
 const stale={...server,id:undefined,duration_minutes:20,progress_content:'旧完成说明',display_metadata:{source:'resource_development',quantity:5}}
 assert.deepEqual(mergeAnnotationOperationRows([manual],[server]),[manual,server])
 const merged=mergeAnnotationOperationRows([manual,stale,stale],[server,server])
 assert.equal(merged.length,2);assert.equal(merged[0],manual);assert.equal(merged[1].duration_minutes,80)
 assert.equal(merged[1].progress_content,'最新完成说明');assert.equal(merged[1].display_metadata.quantity,5)
 assert.deepEqual(mergeAnnotationOperationRows([manual,stale],[]),[manual])
})

test('移除或清空任务类型时解绑旧类型关联，但保留已填写的具体任务与统计字段',()=>{
 const empty=newReportRow()
 updateRowTypes(empty,['笔译项目'])
 assert.equal(hasReportRowFollowingContent(empty),false)

 const filled=newReportRow()
 updateRowTypes(filled,['笔译项目'])
 applyReportProject(filled,{id:'p1',order_no:'TP-001',project_name:'示例项目',project_type:'笔译项目',client_name:'示例客户'})
 filled.progress_content='已完成初稿核对与术语统一'
 filled.display_metadata.quantity='2'
 filled.display_metadata.quantity_unit='份'
 filled.duration_minutes=45
 assert.equal(hasReportRowFollowingContent(filled),true)

 clearReportRowTypeSelection(filled)
 assert.deepEqual(filled.display_metadata.report_types,[])
 assert.equal(filled.task_type,'非项目工作')
 assert.equal(filled.display_metadata.project_id,undefined)
 assert.equal(filled.display_metadata.selected_project_type,undefined)
 assert.equal(filled.display_metadata.selected_project_name,undefined)
 assert.equal(filled.progress_content,'已完成初稿核对与术语统一')
 assert.equal(filled.display_metadata.quantity,'2')
 assert.equal(filled.display_metadata.quantity_unit,'份')
 assert.equal(filled.duration_minutes,45)
})

test('切换至开发工作关联任务时，已有具体任务仅在新内容不同且非空时才询问替换',()=>{
 assert.equal(shouldConfirmDevelopmentContentOverwrite('','开发任务自带内容'),false)
 assert.equal(shouldConfirmDevelopmentContentOverwrite('我已填写的具体任务',''),false)
 assert.equal(shouldConfirmDevelopmentContentOverwrite('我已填写的具体任务','我已填写的具体任务'),false)
 assert.equal(shouldConfirmDevelopmentContentOverwrite('我已填写的具体任务','开发任务自带内容'),true)
})

test('开发任务默认过滤按执行人为本人匹配，支持单执行人与多执行人，不按安排人误匹配',()=>{
 const me={userId:'u-me',userName:'张三'}
 assert.equal(isCurrentUserDevelopmentExecutor({arranger_id:'u-me',arranger_name:'张三',executor_id:'u-other',executor_name:'李四'},me),false)
 assert.equal(isCurrentUserDevelopmentExecutor({arranger_id:'u-other',arranger_name:'李四',executor_id:'u-me',executor_name:'张三'},me),true)
 assert.equal(isCurrentUserDevelopmentExecutor({arranger_id:'u-other',executor_id:'u-other',executor_ids:['u-other','u-me']},me),true)
 assert.equal(isCurrentUserDevelopmentExecutor({arranger_id:'u-other',executor_id:'u-other',allocations:[{executor_id:'u-other',executor_name:'李四'},{executor_id:'u-me',executor_name:'张三'}]},me),true)
 assert.equal(isCurrentUserDevelopmentExecutor({executor_name:'李四、张三'},{userId:'',userName:'张三'}),true)
 assert.equal(isCurrentUserDevelopmentExecutor({executor_name:'李四、王五'},{userId:'',userName:'张三'}),false)
})

test('中午加班时段解析、禁用范围、默认定位与空值规范化',()=>{
 assert.equal(parseClockMinutes('12:00'),720)
 assert.equal(parseClockMinutes('13:30'),810)
 assert.equal(parseClockMinutes(''),null)
 assert.equal(parseClockMinutes(null),null)
 assert.equal(parseClockMinutes('24:00'),null)

 assert.equal(isValidLunchStart('12:00'),true)
 assert.equal(isValidLunchStart('13:29'),true)
 assert.equal(isValidLunchStart('13:30'),false)
 assert.equal(isValidLunchStart('11:59'),false)

 assert.equal(isValidLunchWindow('12:00','13:30'),true)
 assert.equal(isValidLunchWindow('12:30','12:30'),false)
 assert.equal(isValidLunchWindow('12:30','12:15'),false)
 assert.equal(isValidLunchWindow('12:00','13:31'),false)
 assert.equal(lunchDurationMinutes('12:05','12:50'),45)
 assert.equal(lunchDurationMinutes('12:50','12:20'),0)

 assert.equal(lunchDisabledHours('start').includes(12),false)
 assert.equal(lunchDisabledHours('start').includes(13),false)
 assert.equal(lunchDisabledHours('start').includes(11),true)
 assert.equal(lunchDisabledHours('start').includes(14),true)
 assert.equal(lunchDisabledHours('end','12:59').includes(12),true)
 assert.equal(lunchDisabledHours('end','12:59').includes(13),false)

 assert.deepEqual(lunchDisabledMinutes('start',12),[])
 assert.equal(lunchDisabledMinutes('start',13).includes(29),false)
 assert.equal(lunchDisabledMinutes('start',13).includes(30),true)
 assert.equal(lunchDisabledMinutes('end',12,'12:20').includes(20),true)
 assert.equal(lunchDisabledMinutes('end',12,'12:20').includes(21),false)
 assert.equal(lunchDisabledMinutes('end',13,'13:10').includes(10),true)
 assert.equal(lunchDisabledMinutes('end',13,'13:10').includes(11),false)
 assert.equal(lunchDisabledMinutes('end',13,'13:10').includes(30),false)
 assert.equal(lunchDisabledMinutes('end',13,'13:10').includes(31),true)

 const startDefault=lunchDefaultPickerDate('start')
 assert.equal(startDefault.getHours(),12)
 assert.equal(startDefault.getMinutes(),0)
 assert.equal(lunchDefaultPickerDate('start'),startDefault)
 const endDefault=lunchDefaultPickerDate('end','12:15')
 assert.equal(endDefault.getHours(),12)
 assert.equal(endDefault.getMinutes(),45)
 const cappedEnd=lunchDefaultPickerDate('end','13:15')
 assert.equal(cappedEnd.getHours(),13)
 assert.equal(cappedEnd.getMinutes(),30)

 const normalized=normalizeReportRow({source_type:'manual',display_metadata:{lunch_overtime:true,lunch_start:'',lunch_end:''}})
 assert.equal(normalized.display_metadata.lunch_start,null)
 assert.equal(normalized.display_metadata.lunch_end,null)
})
