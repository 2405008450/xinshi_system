// 按模板中的实际查询控件接入会话筛选；默认仅盘点，--apply 写入。
import {createRequire} from 'node:module'
import {readFileSync,writeFileSync,readdirSync} from 'node:fs'
import {resolve,relative} from 'node:path'
const root=resolve(import.meta.dirname,'..'),require=createRequire(resolve(root,'frontend/package.json'))
const {parse:parseSfc,compileScript}=require('@vue/compiler-sfc'),{parse}=require('@vue/compiler-dom')
const apply=process.argv.includes('--apply'),report=[]
function files(dir){return readdirSync(dir,{withFileTypes:true}).flatMap(e=>e.isDirectory()?files(resolve(dir,e.name)):e.name.endsWith('.vue')?[resolve(dir,e.name)]:[])}
for(const file of files(resolve(root,'frontend/src'))){
 if(!/[/\\](views|components)[/\\]/.test(file)||/ChatComposer|ReportTypeSelector|TableColumnSettings|AdvancedFilterFieldSearch|Help|FilterDraftScope|DialogFieldSearchHeader|(?:^|[/\\])(?:ColumnHeaderFilter|ConfiguredColumnHeaderFilter|GroupedColumnFilterContent|ListFilterControl|WindowPopover|LanguagePairSelect|AnnotationManagerSelect|ChatAnnotationManagers|InternalMailRecipientSelector|MainTableTools|AnnotationProjectArrangementDialog)\.vue$/.test(file))continue
 const source=readFileSync(file,'utf8'),{descriptor}=parseSfc(source)
 if(!descriptor.scriptSetup||!descriptor.template)continue
 const script=compileScript(descriptor,{id:'filter-inventory'}),bindings=script.bindings
 const states=new Set(),changes=[],containers=[]
 const eligible=name=>['setup-ref','setup-reactive-const','setup-maybe-ref'].includes(bindings[name])&&!/Visible|Open$|Loading|Options|Fields|Ref$|Results|Count|FieldSearch|fieldSearch|DraftScope|selectedColumns|ColumnKeys|mentionQuery|editDate|draftDateOffset|advanced$|^form$|^props$|^options$|^visible$|^settings$|^reset|^create|^serialize|^countActive|^hasActive|^supports|^use|^emptyTeamFilters$|^[A-Z]/.test(name)
 function rootOf(value){return value?.match(/^([A-Za-z_$][\w$]*)(?:\.|\[|$)/)?.[1]}
 function visit(node,inQuery=false){
  if(node.type!==1){for(const c of node.children||[])visit(c,inQuery);return}
  const klass=node.props.find(p=>p.type===6&&p.name==='class')?.value?.content||''
  const query=inQuery||/(?:^|[\s_-])(search|filters?|query)(?:[\s_-]|$)/.test(klass)||/toolbar|controls/.test(klass)&&/查询|搜索|筛选|刷新/.test(node.loc.source)||/^(AdvancedFilterPopover|ColumnHeaderFilter|ConfiguredColumnHeaderFilter|CompactFilterGrid|GroupedColumnFilterContent|NotificationQueryFilters|DiscussionSearchFilters|ChatAnnotationFilters|ArrangementFilterToolbar)$/.test(node.tag)
  if(query&&!inQuery)containers.push(node)
  for(const p of node.props){
   if(p.type!==7||!['model','bind'].includes(p.name))continue
   if(p.name==='bind'&&!['model','model-value','filters','column-filters','keyword','search'].includes(p.arg?.content))continue
   const name=rootOf(p.exp?.content)
   if(name&&eligible(name)&&(query||/filter|search|keyword/i.test(name)))states.add(name)
  }
  for(const c of node.children||[])visit(c,query)
 }
 const ast=parse(descriptor.template.content);visit(ast)
 // 已生效模型可能与输入草稿分离，必须一同恢复，不能只恢复输入框。
 for(const name of Object.keys(bindings))if(eligible(name)&&/^(?:\w*[Ff]ilters?|\w*[Ff]ilterModel|searchForm|queryForm|queryParams|appliedKeyword|appliedFilters|applied|searchKeyword|managerScope|managerIds|managerNames)$/.test(name))states.add(name)
 // 页面级导航也要恢复，否则筛选虽已保存，返回时仍会落到另一个页签。
 for(const name of Object.keys(bindings))if(/^(activeTab|activeSection|activeName|activeCategory|currentTab|tab|pane)$/.test(name)&&eligible(name))states.add(name)
 if(!states.size)continue
 for(const name of Object.keys(bindings))if(/^(page|pageSize|currentPage|pagination|recordPage|recordPageSize|dayPage|dayPageSize|activeDay|activeSection|activeTab|activeName|activeCategory|currentTab|tab)$/.test(name)&&eligible(name))states.add(name)
 for(const node of containers){
  if(/重置|取消筛选|清除筛选|清空.*条件|恢复默认/.test(node.loc.source))continue
  const buttons=[]
  function walk(n){if(n.type===1&&['el-button','button'].includes(n.tag)&&/^(查询|搜索|筛选)$/.test(n.children.filter(c=>c.type===2).map(c=>c.content).join('').trim()))buttons.push(n);for(const c of n.children||[])walk(c)}
  walk(node)
  const button=buttons[0],handler=button?.props.find(p=>p.type===7&&p.name==='on'&&p.arg?.content==='click')?.exp?.content
  if(button&&handler&&/^[\w$]+(?:\(\))?$/.test(handler))changes.push({offset:button.loc.end.offset,text:`<el-button @click="resetRememberedFilters(); ${handler.replace(/\(\)$/, '')}()">重置</el-button>`})
 }
 const module=relative(resolve(root,'frontend/src'),file).replaceAll('\\','/')
 if(source.includes('useFilterSession(')){
  const registered=new Set([...source.matchAll(/useFilterSession\([^\n]*\{([^}]+)\}/g)].flatMap(m=>m[1].split(',').map(s=>s.trim())))
  for(const name of registered)states.delete(name)
  changes.length=0
  if(!states.size)continue
 }
 report.push({file:module,states:[...states],resets:changes.length})
 if(apply){
  let template=descriptor.template.content
  for(const item of changes.sort((a,b)=>b.offset-a.offset))template=template.slice(0,item.offset)+item.text+template.slice(item.offset)
  const imports=source.includes('useFilterSession(')?'':`\nimport { useFilterSession${changes.length?', useFilterSessionReset':''} } from '@/composables/useFilterSession'\n${changes.length?`const resetRememberedFilters = useFilterSessionReset(${JSON.stringify(module)})\n`:''}`
  const edits=[{start:descriptor.template.loc.start.offset,end:descriptor.template.loc.end.offset,value:template},{start:descriptor.scriptSetup.loc.start.offset,end:descriptor.scriptSetup.loc.start.offset,value:imports}]
  function names(pattern){if(pattern.type==='Identifier')return[pattern.name];if(pattern.type==='ObjectPattern')return pattern.properties.flatMap(p=>names(p.value||p.argument));if(pattern.type==='ArrayPattern')return pattern.elements.filter(Boolean).flatMap(names);if(pattern.type==='AssignmentPattern')return names(pattern.left);return[]}
  for(const statement of script.scriptSetupAst||[]){
   if(statement.type!=='VariableDeclaration')continue
   const selected=statement.declarations.flatMap(d=>names(d.id)).filter(name=>states.has(name))
   if(!selected.length)continue
   const positions=new Map()
   for(const name of selected){
    let end=statement.end
    for(const st of script.scriptSetupAst){const exp=st.type==='ExpressionStatement'&&st.expression;if(exp?.callee?.object?.name==='Object'&&exp.callee.property?.name==='assign'&&exp.arguments[0]?.name===name)end=Math.max(end,st.end)}
    const position=descriptor.scriptSetup.loc.start.offset+end
    if(!positions.has(position))positions.set(position,[])
    positions.get(position).push(name)
   }
   for(const [position,names]of positions)edits.push({start:position,end:position,value:`\nuseFilterSession(${JSON.stringify(module)}, { ${names.join(', ')} })\n`})
  }
  let output=source;for(const e of edits.sort((a,b)=>b.start-a.start))output=output.slice(0,e.start)+e.value+output.slice(e.end)
  writeFileSync(file,output)
 }
}
console.log(JSON.stringify(report,null,2))
