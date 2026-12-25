import test from 'node:test'
import assert from 'node:assert/strict'
import {categoryNumber,summarizeReportTypes,reportItemsSortedByType,reportWorkTotals} from '../src/utils/workReportTypeSummary.js'
import {buildWorkTypeOptions,requiresProjectIdentity,projectCategory} from '../src/utils/workReportForm.js'
test('吃晚饭从项目工作移到其他类型，项目小计和非项目总览同步更新',()=>{
 const project=minutes=>({duration_minutes:minutes,display_metadata:{report_types:['标注项目']}})
 for(const type of ['其他项目','项目工作::吃晚饭','项目工作 / 吃晚饭','项目工作::其他项目::吃晚饭','吃晚饭']){
  const dinner={duration_minutes:40,progress_content:'吃晚饭',display_metadata:{report_types:[type],custom_project_type:'吃晚饭'}}
  const items=[dinner,project(100),project(250)]
  const groups=summarizeReportTypes(items)
  assert.deepEqual(groups.map(g=>[g.label,g.minutes]),[['项目工作',350],['其他类型',40]])
  assert.equal(groups[1].children[0].label,'吃晚饭')
  assert.deepEqual(groups[1].tasks[0].records[0].categories,['其他类型 / 吃晚饭'])
  assert.deepEqual(reportWorkTotals(items).map(g=>[g.records.length,g.minutes]),[[2,350],[1,40]])
  assert.equal(reportItemsSortedByType(items).at(-1).item,dinner)
  assert.equal(dinner.display_metadata.report_types[0],type)
 }
 const normal={duration_minutes:15,progress_content:'吃晚饭',display_metadata:{report_types:['其他项目'],custom_project_type:'资料整理'}}
 assert.equal(reportWorkTotals([normal])[0].minutes,15)
 assert.equal(summarizeReportTypes([normal])[0].label,'项目工作')
})
test('招聘平台第五级分别汇总，第四级与各上级不重复计时',()=>{
 const prefix='资源与渠道::人才资源开拓::招聘平台::国外平台::'
 const summary=summarizeReportTypes([{duration_minutes:10,display_metadata:{report_types:[prefix+'Proz',prefix+'领英']}}])[0]
 assert.equal(summary.minutes,10)
 const fourth=summary.children[0].grandchildren[0].fourth_children[0]
 assert.equal(fourth.label,'国外平台');assert.equal(fourth.minutes,10)
 assert.equal(fourth.fifth_children.length,2)
 assert.ok(fourth.fifth_children.every(item=>item.minutes===10))
})

test('三级分类按二级汇总，同一行多选同二级的三级不会重复累计上级',()=>{
 const group=summarizeReportTypes([
  {duration_minutes:10,display_metadata:{report_types:['非项目工作::行政工作::归档','非项目工作::行政工作::复核']}},
  {duration_minutes:20,display_metadata:{report_types:['非项目工作::行政工作::归档']}},
  {duration_minutes:5,display_metadata:{report_types:['非项目工作::行政工作']}}
 ])[0]
 assert.equal(group.minutes,35);assert.equal(group.children[0].minutes,35)
 assert.equal(group.children[0].grandchildren.find(row=>row.label==='归档').minutes,30)
 assert.equal(group.children[0].grandchildren.find(row=>row.label==='复核').minutes,10)
 const options=buildWorkTypeOptions({'项目工作::笔译项目':['复核']})
 const translation=options.find(row=>row.label==='项目工作').children.find(row=>row.label==='笔译项目')
 assert.equal(translation.children[0].value,'笔译项目')
 assert.equal(translation.children[1].value,'项目工作::笔译项目::复核')
 assert.equal(options.some(row=>row.label==='项目工作::笔译项目'),false)
 assert.equal(projectCategory('项目工作::笔译项目::复核'),'笔译项目')
 assert.equal(requiresProjectIdentity({display_metadata:{report_types:['项目工作::笔译项目::复核']}}),true)
})

test('同一类型内相同项目和具体任务累计，不同项目分开，多选类型分别计入',()=>{
 const row=(name,minutes,types,project='p')=>({task_name:name,progress_content:'处理文档',duration_minutes:minutes,display_metadata:{project_id:project,report_types:types}})
 const items=[row('项目甲',10,['笔译项目']),row('项目甲',15,['笔译项目']),row('项目乙',20,['笔译项目'],'q'),row('项目甲',30,['笔译项目','管理工作','管理工作'])]
 const before=JSON.stringify(items),groups=summarizeReportTypes(items)
 const translation=groups.find(group=>group.type==='项目工作'),management=groups.find(group=>group.type==='管理工作')
 assert.equal(translation.minutes,75);assert.equal(translation.tasks.length,2)
 assert.equal(translation.tasks[0].minutes,55);assert.equal(translation.tasks[0].count,3)
 assert.equal(translation.children[0].type,'笔译项目');assert.equal(translation.children[0].minutes,75)
 assert.equal(management.minutes,30);assert.equal(management.tasks[0].count,1)
 assert.equal(JSON.stringify(items),before)
})

test('先汇总斜杠前的大类，再统计同名子类；同一任务多选同一大类的子类不重复计大类时间',()=>{
 const email='邮件+微信+系统沟通等',admin='行政工作'
 const row=(minutes,types)=>({duration_minutes:minutes,display_metadata:{report_types:types}})
 const items=[row(30,[`非项目工作::${email}`]),row(15,[`非项目工作::${admin}`]),row(20,[`非项目工作::${email}`]),row(10,[`非项目工作::${email}`,`非项目工作::${admin}`,`非项目工作::${email}`])]
 const groups=summarizeReportTypes(items)
 assert.equal(groups.length,1);assert.equal(groups[0].label,'非项目工作');assert.equal(groups[0].minutes,75)
 assert.equal(groups[0].children.length,2)
 assert.equal(groups[0].children.find(child=>child.type===email).minutes,60)
 assert.equal(groups[0].children.find(child=>child.type===admin).minutes,25)
 const legacy=summarizeReportTypes([{task_type:`非项目工作 / ${email}`,duration_minutes:5}])
 assert.equal(legacy[0].type,'非项目工作');assert.equal(legacy[0].children[0].label,email)
})

test('排序依次按大类、子类聚拢；同一子类保持原明细顺序',()=>{
 const row=type=>({display_metadata:{report_types:[type]}})
 const sorted=reportItemsSortedByType([row('非项目工作::邮件'),row('财务工作::客户对账'),row('非项目工作::行政'),row('非项目工作::邮件')])
 const email=sorted.filter(row=>[0,3].includes(row.index))
 assert.deepEqual(email.map(row=>row.index),[0,3])
 assert.equal(sorted.indexOf(email[1])-sorted.indexOf(email[0]),1)
 const positions=sorted.map((row,index)=>row.index===1?null:index).filter(index=>index!==null)
 assert.equal(positions.at(-1)-positions[0],2)
})

test('按第一任务类型稳定排序，每个原始明细只出现一次并保留原索引',()=>{
 const items=[{task_type:'管理工作',duration_minutes:30},{task_type:'笔译项目',duration_minutes:15},{task_type:'管理工作',duration_minutes:10}]
 const sorted=reportItemsSortedByType(items)
 assert.equal(sorted.length,3);assert.equal(new Set(sorted.map(row=>row.index)).size,3)
 const management=sorted.filter(row=>row.item.task_type==='管理工作')
 assert.deepEqual(management.map(row=>row.index),[0,2])
 assert.equal(Math.abs(sorted.indexOf(management[0])-sorted.indexOf(management[1])),1)
 assert.deepEqual(summarizeReportTypes([]),[])
})
test('项目工作及其子类整体排在最前，空分类的历史任务也保留',()=>{
 const row=type=>({display_metadata:{report_types:type?[type]:[]},duration_minutes:5})
 const items=[row('财务工作::对账'),row('标注项目'),row('非项目工作::行政'),row('项目工作::笔译项目::复核'),row('招聘项目'),row()]
 const groups=summarizeReportTypes(items)
 assert.equal(groups[0].type,'项目工作')
 assert.deepEqual(new Set(groups[0].children.map(c=>c.label)),new Set(['标注项目','笔译项目','招聘项目']))
 assert.equal(groups[0].minutes,15)
 assert.equal(groups.find(g=>g.type==='未分类').minutes,5)
 assert.deepEqual(new Set(reportItemsSortedByType(items).slice(0,3).map(r=>r.index)),new Set([1,3,4]))
})
test('10 项任务分列 12 行时多选任务共用序号，累计时间不重复',()=>{
 const items=Array.from({length:10},(_,index)=>({task_name:String(index),duration_minutes:30,
   display_metadata:{report_types:index===3?['沟通与协作::邮件','沟通与协作::系统群聊','沟通与协作::微信']:['标注项目']}}))
 const groups=summarizeReportTypes(items)
 const rows=groups.flatMap(group=>group.children.flatMap(child=>child.tasks))
 assert.equal(rows.length,12)
 assert.deepEqual([...new Set(rows.map(row=>row.numbers))],items.map((_,i)=>String(i+1)))
 assert.deepEqual(rows.filter(row=>row.multiple.length).map(row=>row.numbers),['10','10','10'])
 assert.equal(rows.at(-1).multiple[0].categories.length,3)
 assert.equal(groups[1].minutes,30)
 assert.deepEqual([1,2,10,11,20,21].map(categoryNumber),['一','二','十','十一','二十','二十一'])
})

test('相同任务合并时只有实际多选的记录在另一分类复用序号',()=>{
 const items=[['笔译项目'],['笔译项目','管理工作'],['笔译项目']].map((report_types,index)=>({duration_minutes:index+1,display_metadata:{report_types}}))
 const groups=summarizeReportTypes(items)
 assert.deepEqual(groups[0].children[0].tasks[0].records.map(record=>record.item),items)
 assert.equal(groups[1].children[0].tasks[0].records[0].item,items[1])
 assert.equal(groups[0].children[0].tasks[0].numbers,'1、2、3')
 assert.equal(groups[0].children[0].tasks[0].multiple[0].number,2)
 assert.equal(groups[1].children[0].tasks[0].numbers,'2')
})
test('项目与非项目按原始任务互斥统计，混合多选只计一次',()=>{
 const items=['笔译项目','项目工作::口译项目::复核','标注项目','招聘项目','其他项目','配音项目','字幕项目','新咨询对接','开发任务','财务工作::其他对账','非项目工作::笔译项目','公证项目','认证项目']
   .map(type=>({duration_minutes:10,display_metadata:{report_types:[type]}}))
 items.push({duration_minutes:30,display_metadata:{report_types:['沟通与协作::邮件','笔译项目','招聘项目']}})
 const [project,other]=reportWorkTotals(items)
 assert.deepEqual(project.records.map(r=>r.number),[1,2,3,4,5,14])
 assert.equal(project.minutes,80)
 assert.equal(other.records.length,8)
 assert.equal(other.minutes,80)
 assert.equal(project.records.at(-1).item,items.at(-1))
 assert.deepEqual(reportWorkTotals().map(group=>group.minutes),[0,0])
})
