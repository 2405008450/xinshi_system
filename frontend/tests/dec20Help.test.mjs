import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {financeWorkflowSections} from '../src/utils/financeWorkflowHelp.js'
import {chatNavigationHelpSections} from '../src/utils/chatNavigationHelp.js'

test('12月20日外派、口译及周末值班帮助入口与按钮截图',()=>{
  const recruitment=buildModuleHelp('/recruitment-details','招聘项目')
  const text=JSON.stringify(recruitment)
  for(const label of ['生成子订单','付款周期','薪资对比','提交付款请求'])assert.ok(text.includes(label),label)
  assert.ok(JSON.stringify(financeWorkflowSections).includes('刷新付款请求'))
  assert.ok(JSON.stringify(chatNavigationHelpSections).includes('本周末值班人员'))
  const sections=[...financeWorkflowSections,...chatNavigationHelpSections]
  const srcs=new Set(sections.flatMap(s=>s.images||[]).map(i=>i.src).filter(s=>s.startsWith('/help/20261220/')))
  const root=new URL('../public/help/20261220/',import.meta.url)
  assert.ok(srcs.size>=16)
  for(const src of srcs)assert.equal(readFileSync(new URL('../public'+src,import.meta.url)).subarray(0,8).toString('hex'),'89504e470d0a1a0a')
  for(const name of readdirSync(root))assert.ok(srcs.has('/help/20261220/'+name),name)
})
