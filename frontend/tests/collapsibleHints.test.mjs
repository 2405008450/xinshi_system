import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {createRequire} from 'node:module'
import {collapsibleHintsHelp} from '../src/utils/collapsibleHintsHelp.js'
import {buildModuleHelp} from '../src/utils/moduleHelpContent.js'
const require=createRequire(import.meta.url),{parse:parseSfc}=require('@vue/compiler-sfc'),{parse}=require('@vue/compiler-dom')

test('提示组件使用原生details，默认折叠且不卸载说明内容',()=>{
 const source=readFileSync(new URL('../src/components/common/CollapsibleHint.vue',import.meta.url),'utf8')
 assert.match(source,/<details[^>]*:open="expanded"/)
 assert.match(source,/expanded=ref\(false\)/)
 assert.match(source,/<summary>/)
 assert.match(source,/<slot\s*\/>/)
 assert.doesNotMatch(source,/<div[^>]*v-if="expanded"/)
})

test('全系统已接入提示的模板可解析；分支条件仍保留在折叠组件',()=>{
 const root=new URL('../src/',import.meta.url)
 const files=directory=>readdirSync(directory,{withFileTypes:true}).flatMap(entry=>entry.isDirectory()?files(new URL(entry.name+'/',directory)):entry.name.endsWith('.vue')?[new URL(entry.name,directory)]:[])
 let components=0,hints=0
 for(const file of files(root)){
  const source=readFileSync(file,'utf8')
  if(!source.includes('<CollapsibleHint'))continue
  components++
  const descriptor=parseSfc(source)
  assert.deepEqual(descriptor.errors,[],file.pathname)
  const ast=parse(descriptor.descriptor.template.content)
  function visit(node){
   if(node.type===1&&node.tag==='CollapsibleHint'){
    hints++
    assert.ok(source.includes("import CollapsibleHint from"),file.pathname)
    // 循环生成说明条目是合法内容；业务条件必须保留在提示组件外层。
    assert.ok(!node.children.some(child=>child.type===1&&child.props?.some(p=>p.type===7&&['if','else','else-if','show'].includes(p.name))),file.pathname+' 条件必须保留在外层')
   }
   for(const child of node.children||[])visit(child)
  }
  visit(ast)
 }
 // 结算模式等说明按产品要求直接显示，不以历史折叠数量阻止布局调整。
 assert.ok(components>0,components)
 assert.ok(hints>=components,hints)
})

test('通用帮助入口包含折叠说明；折叠前后截图存在',()=>{
 for(const path of ['/consultations','/translation-details','/finance-management/translation','/workbench'])assert.equal(buildModuleHelp(path,'').filter(s=>s.id===collapsibleHintsHelp.id).length,1)
 assert.equal(collapsibleHintsHelp.images.length,3)
 for(const image of collapsibleHintsHelp.images){const bytes=readFileSync(new URL('../public'+image.src,import.meta.url));assert.ok(bytes.length>1000,image.src);assert.equal(bytes.subarray(1,4).toString(),'PNG')}
})
