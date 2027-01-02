import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {parse,babelParse} from '@vue/compiler-sfc'
import {parse as parseTemplate} from '@vue/compiler-dom'
const sourceRoot=fileURLToPath(new URL('../src',import.meta.url))
const windowFileCache=new Map()
function componentFile(importer,specifier){
 return specifier.startsWith('@/')?path.resolve(sourceRoot,specifier.slice(2)):specifier.startsWith('.')?path.resolve(path.dirname(importer),specifier):null
}
function someNode(node,predicate){
 if(!node||typeof node!=='object')return false
 if(Array.isArray(node))return node.some(child=>someNode(child,predicate))
 if(predicate(node))return true
 return Object.entries(node).some(([key,value])=>!['loc','extra','comments','tokens'].includes(key)&&value&&typeof value==='object'&&someNode(value,predicate))
}
export function canDeferWindowLifecycle(source){
 const {descriptor}=parse(source),script=descriptor.scriptSetup
 if(!script)return !descriptor.script
 let ast
 try{ast=babelParse(script.content,{sourceType:'module',plugins:[...(/tsx?|typescript/.test(script.lang||'')?['typescript']:[]),...(/jsx|tsx/.test(script.lang||'')?['jsx']:[])]}).program}catch{return false}
 const aliases=new Set(['visible','isVisible','opened','isOpen','dialogVisible','modelValue']),variables=new Map(),watchNames=new Set(['watch'])
 someNode(ast,node=>{
  if(node.type==='ImportSpecifier'&&node.imported?.name==='watch')watchNames.add(node.local.name)
  if(node.type==='VariableDeclarator'&&node.id.type==='Identifier')variables.set(node.id.name,node.init)
  return false
 })
 const visibility=node=>someNode(node,item=>
  /MemberExpression$/.test(item.type)&&['modelValue','visible'].includes(item.computed?item.property?.value:item.property?.name)||
  item.type==='Identifier'&&aliases.has(item.name)||item.type==='StringLiteral'&&['modelValue','visible'].includes(item.value))
 for(let depth=0;depth<8;depth++){
  let changed=false
  for(const [name,value]of variables){
   // defineProps 的字段声明并不是一个可见性 ref，不能把 props 整体误当成开关。
   if(someNode(value,node=>node.type==='CallExpression'&&['defineProps','defineEmits'].includes(node.callee?.name)))continue
   if(!aliases.has(name)&&(visibility(value)||someNode(value,node=>node.type==='CallExpression'&&node.callee?.name==='defineModel'))){aliases.add(name);changed=true}
  }
  if(!changed)break
 }
 function resolve(node,depth=0){return depth<8&&node?.type==='Identifier'&&variables.has(node.name)?resolve(variables.get(node.name),depth+1):node?.type==='TSAsExpression'?resolve(node.expression,depth+1):node}
 function immediate(node){
  node=resolve(node);if(node?.type!=='ObjectExpression')return false
  for(const prop of [...node.properties].reverse()){
   if(prop.type==='SpreadElement')return false
   if((prop.key?.name||prop.key?.value)==='immediate')return resolve(prop.value)?.value===true
  }
  return false
 }
 return !someNode(ast,node=>{
  if(node.type!=='CallExpression')return false
  const name=node.callee?.name||node.callee?.property?.name
  if(watchNames.has(name)&&visibility(node.arguments[0])&&!immediate(node.arguments[2]))return true
  // 常驻事件或路由控制器不能随一个关闭的窗口一起延迟创建。
  if(['subscribe','useEventListener','onBeforeRouteLeave','onBeforeRouteUpdate'].includes(name))return true
  return name==='addEventListener'&&someNode(node.callee.object,item=>item.type==='Identifier'&&['window','document','globalThis','self'].includes(item.name))
 })
}
function isWindowFile(filename,depth=0){
 const stamp=fs.statSync(filename).mtimeMs,key=filename+':'+depth,cached=windowFileCache.get(key)
 if(cached?.stamp===stamp)return cached.result
 const result=inspectWindowFile(filename,depth)
 windowFileCache.set(key,{stamp,result})
 return result
}
function inspectWindowFile(filename,depth){
 const source=fs.readFileSync(filename,'utf8')
 const {descriptor}=parse(source,{filename}),template=descriptor.template
 if(!template||template.lang&&template.lang!=='html')return false
 const transparent=new Set(['el-config-provider','ElConfigProvider','template','transition','Transition','teleport','Teleport','KeepAlive','keep-alive'])
 function rootNodes(nodes){return nodes.flatMap(node=>{
  if(node.type===3||node.type===2&&!node.content.trim())return []
  return node.type===1&&transparent.has(node.tag)?rootNodes(node.children||[]):[node]
 })}
 const roots=rootNodes(parseTemplate(template.content).children)
 if(!roots.length||!canDeferWindowLifecycle(source))return false
 const dialogs=['DraggableFormDialog','el-dialog','ElDialog']
 const script=descriptor.scriptSetup?.content||descriptor.script?.content||''
 function closedChildWindow(node){
  const flag=node.props?.find(p=>p.type===7&&p.name==='if')?.exp?.content
  const model=node.props?.find(p=>p.type===7&&p.name==='model'&&!p.arg)?.exp?.content
  return /^[A-Z]/.test(node.tag)&&flag===model&&/^\w+$/.test(flag||'')&&new RegExp('\\b'+flag+'\\s*=\\s*ref\\(\\s*false\\s*\\)').test(script)
 }
 // 主窗口旁允许带有初始关闭的嵌套窗口；常驻字段和按钮仍不允许整块延迟。
 if(roots.every(node=>dialogs.includes(node.tag)||node.tag==='WindowMinibar'||closedChildWindow(node))&&roots.some(node=>dialogs.includes(node.tag)))return true
 // 带常驻按钮/字段的组件不能整个隐藏；纯窗口适配层则递归检查。
 if(depth>=3)return false
 if(roots.length!==1||!/^[A-Z]/.test(roots[0].tag))return false
 const imported=[...script.matchAll(/import\s+([A-Z]\w*)\s+from\s+(['"])([^'"\n]+\.vue)\2/g)].find(match=>match[1]===roots[0].tag)
 const target=imported&&componentFile(filename,imported[3])
 return !!target&&target!==filename&&fs.existsSync(target)&&isWindowFile(target,depth+1)
}

export function transformDeferredWindows(source,filename){
 const {descriptor}=parse(source,{filename}),template=descriptor.template,script=descriptor.scriptSetup
 if(!template||!script||template.lang&&template.lang!=='html')return null
 const imports=new Map(),edits=[],triggers=[],preloads=new Map(),declarations=[]
 for(const match of script.content.matchAll(/import\s+([A-Z]\w*)\s+from\s+(['"])([^'"\n]+\.vue)\2\s*;?/g)){
  const target=componentFile(filename,match[3])
  if(!target||!fs.existsSync(target))continue
  imports.set(match[1],{match,uses:[],safe:true,window:isWindowFile(target)})
 }
 for(const match of script.content.matchAll(/const\s+([A-Z]\w*)\s*=\s*defineAsyncComponent\s*\(\s*\(\s*\)\s*=>\s*import\(\s*(['"])([^'"\n]+\.vue)\2\s*\)\s*\)/g)){
  const target=componentFile(filename,match[3])
  if(!target||!fs.existsSync(target))continue
  imports.set(match[1],{match,async:true,uses:[],safe:true,window:isWindowFile(target)})
 }
 if(!imports.size)return null
 function visit(node,guarded=false,inForm=false,explicitDeferred=false){
  if(node.type===1&&['button','el-button'].includes(node.tag))triggers.push(node)
  if(node.type===1&&imports.has(node.tag)){
   const entry=imports.get(node.tag),model=node.props.find(p=>p.type===7&&p.name==='model'&&!p.arg)?.exp?.content
   const ref=node.props.some(p=>p.type===6&&p.name==='ref'||p.type===7&&p.name==='bind'&&p.arg?.content==='ref')
   const conditional=node.props.some(p=>p.type===7&&['if','else','else-if','for','show'].includes(p.name))
   if(ref||!model||!/(?:visible|opened|open$|show)/i.test(model))entry.safe=false
   entry.uses.push({node,model,conditional,guarded,ref,inForm,explicitDeferred})
  }
  const nested=guarded||node.type===1&&['DraggableFormDialog','el-dialog','ElDialog','el-tab-pane','el-collapse-item','LazyDisclosureBody','CollapsibleHint','FinanceSettingsDisclosure','DeferredWindow'].includes(node.tag)
  for(const child of node.children||[]){
   const reference=child.props?.some(p=>p.type===7&&p.name==='slot'&&p.arg?.content==='reference')
   const popover=node.type===1&&['WindowPopover','el-popover','ElPopover'].includes(node.tag)&&!reference
   visit(child,nested||popover||node.type===1&&node.tag==='details'&&child.tag!=='summary',inForm||['AppForm','el-form','ElForm'].includes(node.tag),explicitDeferred||node.tag==='DeferredWindow')
  }
 }
 visit(parseTemplate(template.content))
 let converted=0,wrapped=0
 for(const [name,entry]of imports){
  if(!entry.uses.length)continue
  // 调用方本来就按条件挂载的组件，仅拆代码，不改变任何初始化/销毁语义。
  // 不能因内部有常驻监听而把一个关闭的发票或报告窗口整包带入列表首屏。
  const windowBoundary=entry.window||/(?:Dialog|Modal|Composer|Workspace|Window)\.vue$/.test(entry.match[3])
  if(windowBoundary&&entry.uses.every(use=>!use.ref&&use.node.props.some(p=>p.type===7&&['if','else-if','else'].includes(p.name)))){
   if(entry.async)continue
   const {match}=entry,start=script.loc.start.offset+match.index
   edits.push([start,start+match[0].length,''])
   declarations.push(`const ${name}=__deferWindowAsync(()=>import(${JSON.stringify(match[3])}))\n`)
   converted++;continue
  }
  if(entry.uses.every(use=>use.guarded&&!use.ref)){
   if(entry.async)continue
   // 延迟整个窗口或分区；普通表单字段一起打包，避免首开产生组件请求瀑布。
   const framework=/[\\/]components[\\/]common[\\/](?:AppForm|DraggableFormDialog|WindowPopover)\.vue$/.test(filename)
   if(!entry.window&&!framework&&!entry.uses.every(use=>!use.inForm||use.explicitDeferred))continue
   const {match}=entry,start=script.loc.start.offset+match.index
   edits.push([start,start+match[0].length,''])
   declarations.push(`const ${name}=__deferWindowAsync(()=>import(${JSON.stringify(match[3])}))\n`)
   converted++;continue
  }
  if(!entry.window||!entry.safe)continue
  // 已受 v-if 控制的窗口只拆代码；v-show/循环/else 链不改变结构。
  if(entry.uses.some(use=>use.conditional&&!use.node.props.some(p=>p.type===7&&p.name==='if')))continue
  if(entry.async&&entry.uses.every(use=>use.conditional||use.guarded))continue
  if(!entry.async){
   const {match}=entry,start=script.loc.start.offset+match.index
   edits.push([start,start+match[0].length,''])
   declarations.push(`const ${name}=__deferWindowAsync(()=>import(${JSON.stringify(match[3])}))\n`)
  }
  for(const {node,model,conditional,guarded}of entry.uses){
   if(/^[\w.]+$/.test(model)){
    const key=model.replace(/\s/g,'')+'=true'
    if(!preloads.has(key))preloads.set(key,new Set())
    preloads.get(key).add(name)
   }
   if(conditional||guarded)continue
   const start=template.loc.start.offset+node.loc.start.offset,end=template.loc.start.offset+node.loc.end.offset
   edits.push([start,start,`<DeferredWindow :active="${model.replaceAll('"','&quot;')}">`],[end,end,'</DeferredWindow>'])
   wrapped++
  }
  converted++
 }
 if(!converted)return null
 for(const node of triggers){
  const click=node.props.find(p=>p.type===7&&p.name==='on'&&p.arg?.content==='click')?.exp?.content?.replace(/\s/g,'')
  const names=preloads.get(click);if(!names?.size)continue
  const expression=[...names].map(name=>`${name}.__asyncLoader().catch(()=>{})`).join(';')
  const events=['pointerenter','focus'].filter(event=>!node.props.some(p=>p.type===7&&p.name==='on'&&p.arg?.content===event)).map(event=>` @${event}="${expression}"`).join('')
  const position=template.loc.start.offset+node.loc.start.offset+node.tag.length+1
  if(events)edits.push([position,position,events])
 }
 const helperImport=declarations.length?"import {defineAsyncComponent as __deferWindowAsync} from 'vue'\n":''
 const guardImport=wrapped&&!/import\s+DeferredWindow\s+from\s/.test(script.content)?"import DeferredWindow from '@/components/common/DeferredWindow.js'\n":''
 edits.push([script.loc.start.offset,script.loc.start.offset,'\n'+helperImport+guardImport+declarations.join('')])
 let result=source
 for(const[start,end,text]of edits.sort((a,b)=>b[0]-a[0]))result=result.slice(0,start)+text+result.slice(end)
 return result
}
export default function deferredWindows(){return{name:'xinshi-deferred-windows',enforce:'pre',buildStart(){windowFileCache.clear()},watchChange(){windowFileCache.clear()},handleHotUpdate(){windowFileCache.clear()},transform(source,id){if(!id.endsWith('.vue')||id.includes('node_modules'))return null;const result=transformDeferredWindows(source,id);return result?{code:result,map:null}:null}}}
