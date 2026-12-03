// 为只有查询输入、没有清除入口的筛选区补重置；不处理编辑表单或选择值。
import {createRequire} from 'node:module'
import {readFileSync,writeFileSync,readdirSync} from 'node:fs'
import {resolve,relative} from 'node:path'
const root=resolve(import.meta.dirname,'..'),require=createRequire(resolve(root,'frontend/package.json'))
const {parse:parseSfc}=require('@vue/compiler-sfc'),{parse}=require('@vue/compiler-dom')
const apply=process.argv.includes('--apply'),report=[]
function files(dir){return readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(resolve(dir,e.name)):e.name.endsWith('.vue')?[resolve(dir,e.name)]:[])}
for(const file of files(resolve(root,'frontend/src'))){
 const source=readFileSync(file,'utf8'),{descriptor}=parseSfc(source)
 if(!descriptor.scriptSetup||!descriptor.template||!source.includes('useFilterSession('))continue
 if(/重置|清空.*筛选|清除.*筛选|取消筛选|清空.*条件|@reset/.test(descriptor.template.content))continue
 const registered=new Set([...source.matchAll(/useFilterSession\([^\n]*\{([^}]+)\}/g)].flatMap(m=>m[1].split(',').map(s=>s.trim())))
 let input,handler
 function visit(n){
  if(input)return
  if(n.type===1&&['el-input','el-select','el-date-picker','el-radio-group'].includes(n.tag)&&!n.props.some(p=>p.type===7&&['if','else','else-if','for'].includes(p.name))){
   const model=n.props.find(p=>p.type===7&&p.name==='model')?.exp?.content
   const query=n.props.find(p=>p.type===7&&p.name==='on'&&p.arg?.content==='keyup'&&p.modifiers.some(m=>(m.content||m)==='enter'))||n.props.find(p=>p.type===7&&p.name==='on'&&p.arg?.content==='input')||n.props.find(p=>p.type===7&&p.name==='on'&&p.arg?.content==='change')
   const root=model?.match(/^([\w$]+)(?:\.[\w$]+)*$/)?.[1]
   if(root&&registered.has(root)&&(!query||/^[\w$]+(?:\(\))?$/.test(query.exp?.content))&&(n.tag==='el-input'||!query||/^(query|search|refresh|load|loadData)(?:\(\))?$/.test(query.exp?.content))){input=n;handler=query?.exp.content.replace(/\(\)$/,'')}
  }
  for(const c of n.children||[])visit(c)
 }
 visit(parse(descriptor.template.content))
 if(!input)continue
 const module=relative(resolve(root,'frontend/src'),file).replaceAll('\\','/')
 const keys=[...registered].filter(key=>!/^(active|tab$|pane$)/.test(key))
 const button=`<el-button @click="resetRememberedFilters(${JSON.stringify(keys).replaceAll('"', "'")})${handler?`; ${handler}('')`:''}">重置</el-button>`
 report.push({file:module,keys,handler})
 if(apply){
  let output=source
  const position=descriptor.template.loc.start.offset+input.loc.end.offset
  output=output.slice(0,position)+button+output.slice(position)
  output=output.replace("import { useFilterSession } from '@/composables/useFilterSession'",`import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'\nconst resetRememberedFilters = useFilterSessionReset(${JSON.stringify(module)})`)
  writeFileSync(file,output)
 }
}
console.log(JSON.stringify(report,null,2))
