import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {dec02Sections,dec02ModuleHelp,chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,consultationReportClientHelp,chatProjectFieldsHelp} from '../src/utils/dec02HelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'

test('需求修复及项目详情入口均有对应帮助，截图全部存在',()=>{
 assert.equal(new Set(dec02Sections.map(row=>row.id)).size,dec02Sections.length)
 for(const section of dec02Sections)for(const image of section.images||[]){
  const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
  assert.ok(bytes.subarray(0,2).equals(Buffer.from([255,216])) || bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])),image.src);assert.ok(bytes.length>2000,image.src)
 }
 for(const section of [chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,chatProjectFieldsHelp])assert.ok(chatNavigationHelpSections.some(row=>row.id===section.id))
 assert.ok(dec02ModuleHelp('/chat','会话').some(row=>row.id===chatProjectFieldsHelp.id))
 assert.ok(buildModuleHelp('/consultations','新咨询管理').some(row=>row.id===consultationReportClientHelp.id))
 assert.ok(dec02ModuleHelp('/workbench').some(row=>row.id===teamAttendanceHelp.id))
 assert.match(chatTaskbarHelp.steps.join(''),/默认10条/)
 assert.match(chatTaskbarHelp.steps.join(''),/关闭窗口只收起窗口/)
 assert.match(teamAttendanceHelp.steps.join(''),/400毫秒/)
})
