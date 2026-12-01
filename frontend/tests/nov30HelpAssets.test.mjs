import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as help from '../src/utils/nov30HelpContent.js'
import {workReportHelpSections} from '../src/utils/workReportHelp.js'

test('本批入口和界面帮助引用的截图均存在且可读取',()=>{
 const sections=[...Object.values(help).filter(value=>value?.images),...workReportHelpSections]
 const paths=new Set(sections.flatMap(section=>(section.images||[]).map(image=>image.src)).filter(path=>path?.startsWith('/help/20261130/')))
 assert.ok(paths.size>=15)
 for (const path of paths) {
  const data = readFileSync(new URL('../public' + path, import.meta.url))
  assert.ok(data.length > 1000, path)
  if (/\.jpe?g$/i.test(path)) {
   assert.equal(data.subarray(0, 3).toString('hex'), 'ffd8ff', path)
  } else {
   assert.equal(data.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', path)
  }
 }
})
