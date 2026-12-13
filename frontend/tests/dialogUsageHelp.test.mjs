import test from 'node:test'
import assert from 'node:assert/strict'
import {resolveDialogHelpScope,dialogUsageContent} from '../src/utils/dialogUsageHelp.js'

test('operation dialogs stay local even on a large parent route or many fields',()=>{
  for(const title of ['小量新增','编辑子订单','批量新增子订单','二级子客户','读取路径','新增班次','恢复自动统计','调整主负责人','交接主负责人及项目','删除记录','导出项目','修改客户经理']){
    assert.equal(resolveDialogHelpScope({title,fields:Array(20).fill('字段'),tabs:['甲','乙','丙']}),'local')
  }
  assert.equal(resolveDialogHelpScope({title:'客户管理 · 编辑窗口',classes:'client-form-dialog'}),'module')
  assert.equal(resolveDialogHelpScope({title:'编辑项目详情'}),'module')
  assert.equal(resolveDialogHelpScope({title:'当前窗口',tabs:['基本','财务','项目']}),'local')
  for(const name of ['client-form-dialog','sub-client-editor-dialog','consultation-dialog','project-editor-dialog','interpretation-editor-dialog','annotation-editor-dialog','recruitment-editor','project-suborder-manager-dialog']){
    assert.equal(resolveDialogHelpScope({classes:'el-dialog '+name+' is-maximized'}),'module')
  }
  assert.equal(resolveDialogHelpScope({title:'小量新增',classes:'suborder-editor-dialog',fields:Array(24).fill('名称')}),'local')
  assert.equal(resolveDialogHelpScope({title:'项目管理帮助'}),'none')
  assert.equal(resolveDialogHelpScope({title:'客户历史',scope:'module'}),'module')
  assert.equal(resolveDialogHelpScope({title:'编辑账号',fields:['姓名','邮箱']}),'local')
  assert.equal(resolveDialogHelpScope({title:'新增客户联系人',fields:['姓名','部门']}),'local')
  assert.equal(resolveDialogHelpScope({title:'新增客户跟进行动',fields:['行动名称','说明']}),'local')
  assert.equal(resolveDialogHelpScope({title:'新增项目账号',fields:['账号','说明']}),'local')
  assert.equal(resolveDialogHelpScope({title:'编辑客户',scope:'local'}),'local')
  assert.equal(resolveDialogHelpScope({title:'恢复自动统计',scope:'none'}),'none')
})
test('restore and handover instructions explain only the operation and its exact scope',()=>{
 const restore=dialogUsageContent({title:'恢复自动统计'})
 assert.match(JSON.stringify(restore),/撤销.*人工指定/)
 assert.match(JSON.stringify(restore),/不转交项目/)
 const transfer=dialogUsageContent({title:'交接主负责人及项目'})
 assert.match(JSON.stringify(transfer),/不是该经理全系统的项目/)
 assert.match(JSON.stringify(transfer),/不勾选可只交接/)
 assert.match(JSON.stringify(transfer),/已发客户/)
 assert.doesNotMatch(JSON.stringify(transfer),/高级筛选|外勤管理|客户跟进行动|汇率/)
})
test('fallback instructions use actual local labels and required fields only',()=>{
 const result=dialogUsageContent({title:'编辑账号',fields:[{label:'姓名',required:true},{label:'邮箱',required:false}],buttons:['保存','取消','关闭窗口','帮助']})
 assert.match(JSON.stringify(result),/必填项：姓名/)
 assert.match(JSON.stringify(result),/保存、取消/)
 assert.doesNotMatch(JSON.stringify(result),/客户管理|笔译项目|关闭窗口/)
})
