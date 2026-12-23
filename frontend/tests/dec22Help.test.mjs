import test from 'node:test'
import assert from 'node:assert/strict'
import {readdirSync,readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {customerManagementHelpSections} from '../src/utils/customerManagementHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'

test('分组、项目经理提醒、发票预览与进账详情均可在对应帮助中查阅',()=>{
  for(const [sections,...labels] of [
    [chatNavigationHelpSections,'@全部项目经理','红色数字','人工进账核对','邀请并通知'],
    [financeWorkflowSections,'项目预览（合并结算前）','实际待收同额','匹配说明','确认转交','项目款所属年月','选择具体登记','客户名＋同额＋日期'],
    [buildModuleHelp('/annotation-details','标注项目'),'按部门','@全部项目经理'],
    [buildModuleHelp('/finance-management/translation','笔译财务'),'同额付款登记','查看流水截图']
  ]) for(const label of labels) assert.ok(JSON.stringify(sections).includes(label), label)

  for(const [sections,...labels] of [
    [chatNavigationHelpSections,'确认 @','添加成员','默认宽','引用','删除笔记','恢复双栏','复制图片','打开内部财务群','发送文件'],
    [customerManagementHelpSections,'预览拆分','确认拆分并保存'],
    [financeWorkflowSections,'确认同步翻译方向','绑定支付账户名','50%','截图 / 笔次'],
    [buildModuleHelp('/finance-management/translation','笔译财务'),'添加年份','预览同步范围','不同步其他订单','采用所选参考价','核实并沿用原价','重选范围','再次自动核对','确认关联']
  ]) for(const label of labels) assert.ok(JSON.stringify(sections).includes(label),label)
})

for(const day of ['20261222','20261223']) test(day+' 图文帮助与截图目录一致',()=>{
  const root=new URL('../public/help/'+day+'/',import.meta.url)
  const images=[...financeWorkflowSections,...chatNavigationHelpSections,...customerManagementHelpSections]
    .flatMap(s=>s.images||[]).filter(image=>image.src.startsWith('/help/'+day+'/'))
  assert.deepEqual([...new Set(images.map(i=>i.src.split('/').pop()))].sort(),readdirSync(root).sort())
  for(const image of images){
    assert.ok(image.alt && image.caption)
    assert.equal(readFileSync(new URL('../public'+image.src,import.meta.url)).subarray(0,8).toString('hex'),'89504e470d0a1a0a')
  }
})
