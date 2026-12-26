import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'

test('12月25日按钮说明与演示图片均可从相应帮助入口访问',()=>{
  const pages = [
    [financeWorkflowSections,'重新比对流水','水单直配','整百'],
    [chatNavigationHelpSections,'展开子会话','主部门','会话补充 @'],
    [workReportHelpSections,'午间结束','55 分钟','其他类型'],
    [buildModuleHelp('/project/interpretation','口译项目'),'清空本页','右键','所在微信'],
    [buildModuleHelp('/resource-management/talents','人才总库'),'加入口译项目','语言与证书']
  ]
  const files = new Set()
  for (const [sections,...labels] of pages) {
    for (const label of labels) assert.ok(JSON.stringify(sections).includes(label),label)
    for (const image of sections.flatMap(s=>s.images||[])) {
      if (!image.src?.startsWith('/help/20261225/')) continue
      assert.ok(image.caption && image.alt)
      files.add(image.src.split('/').pop())
      const png=readFileSync(new URL('../public'+image.src,import.meta.url))
      assert.equal(png.subarray(1,4).toString(),'PNG')
    }
  }
  assert.deepEqual([...files].sort(),readdirSync(new URL('../public/help/20261225/',import.meta.url)).sort())
  assert.equal(files.size,23)
})
