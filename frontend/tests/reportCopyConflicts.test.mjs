import test from 'node:test'
import assert from 'node:assert/strict'
import {copyConflictIdentity,findCopyConflicts,resolveCopyConflicts,mergeRestriction} from '../src/utils/reportCopyConflicts.js'
import {flattenReportTypes,filterReportTypes,reportTypeSelectionError,buildReportTypeTree} from '../src/utils/reportTypeCatalog.js'
import {resourceDispatchReportRow} from '../src/utils/resourceDispatchReport.js'
const row=(key,content,types=['笔译项目'],number='TP-001')=>({source_type:'manual',task_type:'项目工作',task_name:'项目一',progress_content:content,duration_minutes:15,display_metadata:{_feedback_key:key,report_types:types,order_no:number,quantity:2,quantity_unit:'页'}})
test('逐级目录保留二至四级可选值，初始只显示一级，不混淆相同子类名称',()=>{
 const tree=buildReportTypeTree(flattenReportTypes({'财务工作':['付款办理'],'财务工作::付款办理':['转账'],'财务工作::付款办理::转账':['核对'],'行政与后勤':['核对'],'开发工作':[]}))
 assert.deepEqual(tree.map(node=>node.label),['财务工作','行政与后勤','开发工作'])
 assert.equal(tree[0].value,null)
 assert.equal(tree[0].children[0].value,'财务工作::付款办理')
 assert.equal(tree[0].children[0].children[0].children[0].value,'财务工作::付款办理::转账::核对')
 assert.notEqual(tree[1].children[0].key,tree[0].children[0].children[0].children[0].key)
 assert.equal(tree[2].value,'开发工作')
})
test('重复判定按编号及五种类型区分，其他类型需完整路径相同',()=>{
 assert.equal(copyConflictIdentity(row('a','')),copyConflictIdentity(row('b','')))
 assert.notEqual(copyConflictIdentity(row('a','')),copyConflictIdentity(row('b','',['标注项目'])))
 assert.equal(copyConflictIdentity(row('a','',['开发工作'],'DT-1')),copyConflictIdentity(row('b','',['开发工作'],'dt-1')))
 assert.notEqual(copyConflictIdentity(row('a','',['财务工作::付款办理::转账'])),copyConflictIdentity(row('b','',['财务工作::付款办理::现金支付'])))
 assert.equal(findCopyConflicts([row('a','原任务'),row('b','新增')],['b']).length,1)
 assert.equal(findCopyConflicts([row('a','原任务'),row('b','新增')],[]).length,0)
})
test('合并累加工作量及用时，叠加不同内容，不修改输入',()=>{
 const rows=[row('a','初审'),row('b','复审')],source=JSON.stringify(rows)
 const result=resolveCopyConflicts(rows,[{action:'merge',keys:['a','b'],parent:'a'}])
 assert.equal(result.length,1);assert.equal(result[0].duration_minutes,30);assert.equal(result[0].display_metadata.quantity,4)
 assert.equal(result[0].progress_content,'初审\n复审');assert.equal(JSON.stringify(rows),source)
 const incompatible=[row('a',''),row('b','')];incompatible[1].display_metadata.quantity_unit='字'
 assert.ok(mergeRestriction(incompatible));assert.throws(()=>resolveCopyConflicts(incompatible,[{action:'merge',keys:['a','b'],parent:'a'}]))
})
test('归为下级保留每项用时；忽略分别保留；跳过旧任务仅保留今日已有',()=>{
 const rows=[row('a','初审'),row('b','复审')]
 const nested=resolveCopyConflicts(rows,[{action:'child',keys:['a','b'],parent:'a'}])
 assert.equal(nested[1].display_metadata.parent_item_key,'a');assert.equal(nested[1].duration_minutes,15)
 assert.deepEqual(resolveCopyConflicts(rows,[{action:'ignore'}]),rows)
 const skipped=resolveCopyConflicts(rows,[{action:'skip_copied',copiedKeys:['b']}])
 assert.equal(skipped.length,1);assert.equal(skipped[0].display_metadata._feedback_key,'a')
 const skippedByItems=resolveCopyConflicts(rows,[{action:'skip_copied',items:[{key:'a',copied:false},{key:'b',copied:true}]}])
 assert.equal(skippedByItems.length,1);assert.equal(skippedByItems[0].display_metadata._feedback_key,'a')
})
test('跨四级关键词检索及限制混选',()=>{
 const options=flattenReportTypes({'财务工作':['付款办理'],'财务工作::付款办理':['转账'],'财务工作::付款办理::转账':['核对'],'开发工作':[]})
 assert.equal(filterReportTypes(options,'核对 财务').length,1)
 assert.equal(filterReportTypes(options,'转账 付款').length,2)
 assert.ok(reportTypeSelectionError(['客户与销售::客户拓展与联系人维护::店铺运营与咨询转接','客户与销售::客户拓展与联系人维护::发朋友圈']))
 assert.equal(reportTypeSelectionError(['沟通与协作::电话沟通','沟通与协作::口头沟通']),'')
})
test('四种执行需求带入预设分类，实际工作量及时间留给本人填写',()=>{
 for(const [kind,name] of Object.entries({circle:'发朋友圈',wechat_public:'发圈（+公众号）',xiaohongshu:'发小红书',post:'发帖'})){
  const value=resourceDispatchReportRow({kind,content:'实际执行说明',batchId:'batch',executionId:'id',snapshot:{currentOrderNo:'AP-1',currentProjectName:'项目'}})
  assert.equal(value.display_metadata.report_types[0],`项目支持与质控::社交媒体协助::${name}`)
  assert.equal(value.duration_minutes,0);assert.equal(value.display_metadata.quantity,'');assert.equal(value.display_metadata.order_no,'AP-1')
 }
})
