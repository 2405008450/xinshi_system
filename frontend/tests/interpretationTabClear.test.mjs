import test from 'node:test'
import assert from 'node:assert/strict'
import {clearInterpretationTab} from '../src/utils/interpretationTabClear.js'
const defaults=()=>({id:'',orderNo:'',projectDate:'',projectStatus:'initial_follow_up',clientManagerId:'self',projectName:'',timeRanges:[{scheduledStart:'',locationDetails:[],languageDirections:[]}],clientId:'',financeDraft:null,roleAssignments:[],requiredInterpreterGender:'',interpreterRequirements:{passport:''},interpreterAssignments:[]})
const edited=()=>({id:'existing',orderNo:'IP-existing',projectDate:'2026-12-25',projectStatus:'project_in_progress',clientManagerId:'manager',updatedAt:'version',projectName:'项目内容',timeRanges:[{scheduledStart:'test',languageDirections:[{languageIds:['zh','en']}]}],clientId:'client',financeDraft:{rates:[{amount:500}]},roleAssignments:[{id:'role'}],requiredInterpreterGender:'不限',interpreterRequirements:{passport:'需护照'},interpreterAssignments:[{translatorId:'one',rates:[{amount:800}],hasOvertime:true,overtime:{amount:100}}]})
test('清空项目信息仅改本页，保留身份版本、状态经理及译员要求安排',()=>{
 const form=edited(),other=JSON.stringify([form.interpreterRequirements,form.interpreterAssignments])
 assert.equal(clearInterpretationTab(form,'project',defaults()),true)
 assert.equal(form.projectName,'');assert.equal(form.clientId,'');assert.equal(form.financeDraft,null);assert.deepEqual(form.roleAssignments,[])
 assert.equal(form.id,'existing');assert.equal(form.orderNo,'IP-existing');assert.equal(form.updatedAt,'version');assert.equal(form.projectDate,'2026-12-25');assert.equal(form.projectStatus,'project_in_progress');assert.equal(form.clientManagerId,'manager')
 assert.equal(JSON.stringify([form.interpreterRequirements,form.interpreterAssignments]),other)
})
test('清空译员页移除全部译员及其费用，项目客户价格和时间保持不变',()=>{
 const form=edited(),project=JSON.stringify([form.projectName,form.clientId,form.financeDraft,form.timeRanges])
 clearInterpretationTab(form,'interpreters',defaults())
 assert.deepEqual(form.interpreterAssignments,[]);assert.deepEqual(form.interpreterRequirements,{passport:''});assert.equal(form.requiredInterpreterGender,'')
 assert.equal(JSON.stringify([form.projectName,form.clientId,form.financeDraft,form.timeRanges]),project)
})
test('新增态清空保留编号及独立默认数组，不影响默认值或无效页签',()=>{
 const form=edited(),empty=defaults();form.id='';form.orderNo='IP-new'
 clearInterpretationTab(form,'project',empty);assert.equal(form.orderNo,'IP-new')
 form.timeRanges[0].locationDetails.push({city:'新值'});assert.deepEqual(empty.timeRanges[0].locationDetails,[])
 const before=JSON.stringify(form);assert.equal(clearInterpretationTab(form,'other',empty),false);assert.equal(JSON.stringify(form),before)
})
