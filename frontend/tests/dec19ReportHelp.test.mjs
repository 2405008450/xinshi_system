import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'

test('工作报告填写说明、整份统计、分类排序及反馈均配有可读取的操作截图',()=>{
  const sections = [...workReportHelpSections, ...buildModuleHelp('/workbench','工作台')]
  for (const [id,buttons,count] of [
    ['report-autosave',['填写说明','自动保存'],2],
    ['reports-period-order',['仅看中午加班','非项目'],3],
    ['reports-type-details',['按任务类型排序','恢复原顺序','展开详情','反馈此项'],4],
  ]) {
    const section = sections.find(item=>item.id===id)
    const text = (section.steps || section.paragraphs).join('')
    for (const button of buttons) assert.ok(text.includes(button),button)
    assert.equal(new Set(section.images.map(image=>image.src)).size,count)
    for (const image of section.images) {
      const file = readFileSync(new URL('../public'+image.src,import.meta.url))
      assert.equal(file.subarray(0,8).toString('hex'),'89504e470d0a1a0a')
      assert.ok(image.alt && image.caption)
    }
  }
})

import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {meetingWorkbenchHelpSections} from '../src/utils/meetingWorkbenchHelp.js'

test('工作台、会议、财务和聊天的入口提供可读取的操作图',()=>{
  const images = new Set()
  for(const [sections,id,button] of [
    [financeWorkflowSections,'incoming-query-dec19','查询最新匹配情况'],
    [financeWorkflowSections,'incoming-assignment-dec19','确认负责并填写'],
    [chatNavigationHelpSections,'incoming-thread-dec19','Shift+Enter 换行'],
    [meetingWorkbenchHelpSections,'meeting-receipts','不能参加'],
    [meetingWorkbenchHelpSections,'received-toolbar-dec19','并排查看'],
    [workReportHelpSections,'report-regions-dec19','填写休息时间'],
  ]){
    const section=sections.find(item=>item.id===id)
    assert.ok(section?.steps.join('').includes(button),id)
    for(const image of section.images){
      const data=readFileSync(new URL('../public'+image.src,import.meta.url))
      assert.equal(data.subarray(0,8).toString('hex'),'89504e470d0a1a0a')
      images.add(image.src)
    }
  }
  assert.equal([...images].filter(src=>src.startsWith('/help/20261219/')).length,18)
})

import {customerManagementHelpSections} from '../src/utils/customerManagementHelp.js'

test('报告、笔译财务、进账截图、合同和邮件策略操作图可从对应帮助读取',()=>{
  const sections=[...customerManagementHelpSections,...financeWorkflowSections,
    ...workReportHelpSections,...buildModuleHelp('/workbench','工作台'),
    ...buildModuleHelp('/system/mail-settings','项目邮件设置')]
  const paths=new Set(sections.flatMap(s=>s.images||[]).map(i=>i.src))
  for(const name of ['loading','retry','merged','page','three','average','bank','contract','files','mail']){
    const src='/help/20261219/dec19-'+name+'.png'
    assert.ok(paths.has(src),src)
    assert.equal(readFileSync(new URL('../public'+src,import.meta.url)).subarray(0,8).toString('hex'),'89504e470d0a1a0a')
  }
})
