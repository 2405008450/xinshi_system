import test from 'node:test'
import assert from 'node:assert/strict'
import {readdirSync,readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {join,relative} from 'node:path'
import {parse} from '@vue/compiler-sfc'
import {parse as parseTemplate} from '@vue/compiler-dom'

const root=fileURLToPath(new URL('../src/',import.meta.url))
function* files(dir){for(const item of readdirSync(dir,{withFileTypes:true})){const path=join(dir,item.name);if(item.isDirectory())yield* files(path);else if(path.endsWith('.vue'))yield path}}
test('所有分页入口提供10/20/50条切换并连接页面大小更新',()=>{
 let count=0
 for(const path of files(root)){
  const source=readFileSync(path,'utf8'),template=parse(source).descriptor.template?.content
  if(!template)continue
  const name=relative(root,path),ast=parseTemplate(template)
  const walk=node=>{
   if(node.tag==='el-pagination'){
    count++
    // 聊天和日期分组使用紧邻分页器的独立条数选择器。
    if(!['ChatListPagination.vue','ResourceDevelopment.vue'].includes(name.split(/[\\/]/).at(-1))){
     const prop=(dir,arg)=>node.props.find(p=>p.type===7&&p.name===dir&&p.arg?.content===arg)
     const sizes=prop('bind','page-sizes')
     assert.ok(sizes,`${name}: 缺少每页条数选项`)
     assert.ok(['[10,20,50]','PAGE_SIZE_OPTIONS'].includes(sizes.exp.content.replace(/\s/g,'')),`${name}: 条数须为10/20/50`)
     const layout=node.props.find(p=>p.name==='layout'),dynamic=prop('bind','layout')
     const layouts=layout?[layout.value.content]:[...(dynamic?.exp?.content||'').matchAll(/'([^']*)'/g)].map(match=>match[1])
     assert.ok(layouts.length&&layouts.every(value=>value.includes('sizes')),`${name}: 分页未显示条数选择器`)
     assert.ok(prop('model','page-size')||prop('on','update:page-size')||prop('on','size-change'),`${name}: 条数切换未连接列表更新`)
    }else assert.match(source,/\[10,\s*20,\s*50\]/,`${name}: 独立条数控件缺少标准选项`)
   }
   for(const child of node.children||[])walk(child)
  }
  walk(ast)
 }
 assert.ok(count>130,`全系统仅检查到${count}个分页器`)
})
