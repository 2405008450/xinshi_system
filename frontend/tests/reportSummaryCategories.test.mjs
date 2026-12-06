import test from 'node:test'
import assert from 'node:assert/strict'
import {defaultWorkCategories,buildWorkTypeOptions} from '../src/utils/workReportForm.js'
import {flattenReportTypes,filterReportTypes} from '../src/utils/reportTypeCatalog.js'

test('个人总结与思考的二级分类与工作报告搜索结果',()=>{
 assert.deepEqual(defaultWorkCategories['个人总结与思考'],['填写工作报告','个人思考'])
 const options=flattenReportTypes(defaultWorkCategories)
 assert.deepEqual(filterReportTypes(options,'工作报告').map(row=>row.value),['管理工作::查看工作报告','个人总结与思考::填写工作报告'])
})

test('旧目录和历史报告不将撤下分类重新加入选择项，历史显示原样保留',()=>{
 const old={...defaultWorkCategories,'管理工作':['填写工作报告','查看工作报告'],'项目支持与质控':['工作报告填写']}
 const rows=[{display_metadata:{report_types:['管理工作::填写工作报告','项目支持与质控::工作报告填写']}}]
 const options=flattenReportTypes(old,rows)
 assert.equal(options.filter(row=>row.retired).length,2)
 assert.equal(options.filter(row=>!row.historical).some(row=>row.value==='管理工作::填写工作报告'),false)
 const roots=buildWorkTypeOptions(old,rows)
 assert.equal(roots.find(root=>root.value==='管理工作').children.some(row=>row.label==='填写工作报告'),false)
 assert.deepEqual(rows[0].display_metadata.report_types,['管理工作::填写工作报告','项目支持与质控::工作报告填写'])
})
