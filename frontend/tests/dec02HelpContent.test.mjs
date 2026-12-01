import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {dec02Sections,dec02ModuleHelp,chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp,consultationReportClientHelp} from '../src/utils/dec02HelpContent.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'

test('六项需求及后续咨询建项修复均有对应帮助，截图全部存在',()=>{
 assert.equal(new Set(dec02Sections.map(row=>row.id)).size,6)
 for(const section of dec02Sections)for(const image of section.images||[]){
  const bytes=readFileSync(new URL('../public'+image.src,import.meta.url))
  assert.equal(bytes[0],255);assert.equal(bytes[1],216);assert.ok(bytes.length>2000,image.src)
 }
 for(const section of [chatTaskbarHelp,chatFolderCollapseHelp,teamAttendanceHelp])assert.ok(chatNavigationHelpSections.some(row=>row.id===section.id))
 assert.ok(buildModuleHelp('/consultations','新咨询管理').some(row=>row.id===consultationReportClientHelp.id))
 assert.ok(dec02ModuleHelp('/workbench').some(row=>row.id===teamAttendanceHelp.id))
 assert.match(chatTaskbarHelp.steps.join(''),/默认10条/)
 assert.match(chatTaskbarHelp.steps.join(''),/关闭窗口只收起窗口/)
 assert.match(teamAttendanceHelp.steps.join(''),/400毫秒/)
})
