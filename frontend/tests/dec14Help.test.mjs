import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {chatDec14HelpSections,meetingDec14HelpSections,resourceDec14HelpSections,dec14ModuleHelp} from '../src/utils/dec14CollaborationHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {meetingWorkbenchHelpSections} from '../src/utils/meetingWorkbenchHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {windowGeometryHelp} from '../src/utils/windowGeometryHelp.js'

test('本日各模块帮助挂载到实际帮助目录，资源帮助不进入财务目录',()=>{
 for(const section of chatDec14HelpSections)assert.ok(chatNavigationHelpSections.some(row=>row.id===section.id))
 for(const section of meetingDec14HelpSections)assert.ok(meetingWorkbenchHelpSections.some(row=>row.id===section.id))
 const resource=buildModuleHelp('/resource-management/resource-development','资源开拓')
 for(const section of resourceDec14HelpSections)assert.ok(resource.some(row=>row.id===section.id))
 assert.deepEqual(dec14ModuleHelp('/finance-management','财务'),[])
 const ids=resource.map(row=>row.id)
 assert.equal(new Set(ids).size,ids.length)
})

test('新图文帮助图片真实存在，PNG 格式和文字说明齐全',()=>{
 const sections=[...chatDec14HelpSections,...meetingDec14HelpSections,...resourceDec14HelpSections,windowGeometryHelp]
 const images=sections.flatMap(row=>row.images||[])
 assert.ok(images.filter(image=>image.src.startsWith('/help/20261214/')).length>=14)
 for(const image of images){
  assert.ok(image.alt&&image.caption)
  const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
  assert.ok(bytes.length>1000,image.src)
  if(image.src.endsWith('.png'))assert.deepEqual([...bytes.subarray(0,8)],[137,80,78,71,13,10,26,10])
 }
})
