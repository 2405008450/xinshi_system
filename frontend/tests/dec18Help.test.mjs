import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
import {customerManagementHelpSections} from '../src/utils/customerManagementHelp.js'
import {pageSplitHelp,countOptionsHelp} from '../src/utils/dec12ProjectHelp.js'

test('12月18日操作图均有帮助入口，API 导入、拆页和路径选择说明与按钮一致',()=>{
  const sections = [
    ...customerManagementHelpSections, pageSplitHelp, countOptionsHelp,
    ...buildModuleHelp('/finance-management/translation','笔译财务'),
    ...buildModuleHelp('/technology-management/ai-usage','AI 订阅与用量'),
    ...buildModuleHelp('/translation-details','笔译项目'),
  ]
  const folder = new URL('../public/help/20261218/',import.meta.url)
  const images = sections.flatMap(s=>s.images||[]).filter(i=>i.src.startsWith('/help/20261218/'))
  const files = [...new Set(images.map(i=>i.src.split('/').at(-1)))].sort()
  assert.deepEqual(files,readdirSync(folder).filter(f=>f.endsWith('.png')).sort())
  for(const file of files)assert.equal(readFileSync(new URL(file,folder)).toString('hex',0,8),'89504e470d0a1a0a',file)
  assert.ok(images.every(i=>i.caption&&i.alt))
  const api=sections.find(s=>s.id==='dec17-ai-usage').steps.join('')
  assert.match(api,/登记接口.*导入账单.*替换.*追加.*保存本月/)
  assert.doesNotMatch(api,/先看看示例|导入月报/)
  assert.match(pageSplitHelp.steps.join(''),/明确单价.*剩余 0\/N 页/)
  assert.match(countOptionsHelp.steps.join(''),/同步路径并回填.*仅回填统计/)
})

test('跨日帮助覆盖进账核对、对账单、聊天截图和 AI 汇总',()=>{
  const sections=['/finance-management/translation','/technology-management/ai-usage','/chat'].flatMap(path=>buildModuleHelp(path,''))
  const images=sections.flatMap(section=>section.images||[]).filter(image=>image.src.startsWith('/help/20261219/'))
  for(const name of ['review-state','review-choice','source-find','boards','chat-retry','ai-report','ai-fx','ai-sync']){
    const image=images.find(item=>item.src.endsWith('/'+name+'.png'))
    assert.ok(image?.alt&&image.caption,name)
    assert.equal(readFileSync(new URL('../public'+image.src,import.meta.url)).toString('hex',0,8),'89504e470d0a1a0a')
  }
  assert.match(sections.find(s=>s.id==='dec17-chat-cats-mentions').paragraphs.join(''),/90 天.*重新加载/)
})
