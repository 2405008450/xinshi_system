import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'
import {recountCoverageHelp, certificateSyncHelp, studentStatementLayoutHelp, managerDealsHelp, mentionGroupingHelp, developmentReportCountHelp, chatLocalPreviewHelp} from '../src/utils/dec15LaterHelp.js'

test('下午补充帮助可从各业务入口访问，截图路径有效且不重复',()=>{
  for(const [path,title,expected] of [
    ['/translation-projects','笔译项目',[recountCoverageHelp,certificateSyncHelp,studentStatementLayoutHelp]],
    ['/consultations','新咨询',[recountCoverageHelp]],
    ['/data-analysis','数据分析',[managerDealsHelp]],
    ['/chat','会话',[mentionGroupingHelp,chatLocalPreviewHelp]],
    ['/resource-development','资源开拓',[developmentReportCountHelp]],
  ]){
    const sections=buildModuleHelp(path,title)
    for(const section of expected)assert.ok(sections.some(row=>row.id===section.id),section.id)
    assert.equal(new Set(sections.map(row=>row.id)).size,sections.length)
  }
  assert.ok(chatNavigationHelpSections.includes(mentionGroupingHelp))
  assert.ok(workReportHelpSections.includes(developmentReportCountHelp))
  const images=[recountCoverageHelp,certificateSyncHelp,studentStatementLayoutHelp,managerDealsHelp,mentionGroupingHelp,developmentReportCountHelp,chatLocalPreviewHelp].flatMap(row=>row.images)
  assert.equal(images.length,14)
  assert.equal(new Set(images.map(row=>row.src)).size,images.length)
  for(const image of images){
    assert.ok(image.alt&&image.caption)
    const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
    assert.ok(bytes.length>1000,image.src)
    assert.deepEqual([...bytes.subarray(0,8)],[137,80,78,71,13,10,26,10])
  }
})
