import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {parse} from '@vue/compiler-sfc'
import {parse as parseTemplate} from '@vue/compiler-dom'

const frontendRoot=fileURLToPath(new URL('..',import.meta.url))
const root=path.join(frontendRoot,'src'),windows=[],sections=[],blocking=[]
function walk(directory){for(const entry of fs.readdirSync(directory,{withFileTypes:true})){
 const filename=path.join(directory,entry.name)
 if(entry.isDirectory())walk(filename)
 else if(entry.name.endsWith('.vue')){
  const source=fs.readFileSync(filename,'utf8'),file=path.relative(frontendRoot,filename).replaceAll('\\','/')
  const {descriptor}=parse(source,{filename});if(!descriptor.template)continue
  function visit(node){
   if(node.type===1){
    const info={file,line:node.loc.start.line,tag:node.tag,title:node.props.find(p=>p.type===6&&['title','label'].includes(p.name))?.value?.content||'',conditional:node.props.some(p=>p.type===7&&p.name==='if')}
    if(/^(?:DraggableFormDialog|el-dialog|ElDialog|WindowPopover|el-popover|ElPopover)$/.test(node.tag))windows.push(info)
    if(/^(?:details|el-tab-pane|el-collapse-item)$/.test(node.tag))sections.push(info)
   }
   for(const child of node.children||[])visit(child)
  }
  visit(parseTemplate(descriptor.template.content))
  for(const match of source.matchAll(/setTimeout\s*\([\s\S]{0,180}?,\s*([1-9]\d{3,})\s*\)/g))blocking.push({file,delay_ms:Number(match[1]),expression:match[0]})
 }
}}
walk(root)
const routes=fs.readFileSync(path.join(root,'router/index.js'),'utf8')
const modules=[...routes.matchAll(/import\(['"]([^'"]+\.vue)['"]\)/g)].map(match=>match[1])
const report={summary:{window_definitions:windows.length,files_with_windows:new Set(windows.map(w=>w.file)).size,folds_and_tabs:sections.length,route_entry_components:new Set(modules).size},windows,sections,modules:[...new Set(modules)],timers_to_review:blocking}
const output=path.resolve(frontendRoot,'../tmp/window-performance-inventory.json');fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify(report,null,2));console.log(JSON.stringify(report.summary))
