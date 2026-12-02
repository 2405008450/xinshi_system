// 使用Vue AST识别说明性提示；--apply显式写入，默认只盘点。不处理状态、错误和交互控件。
import {createRequire} from 'node:module'
import {readFileSync,writeFileSync,readdirSync} from 'node:fs'
import {resolve,relative} from 'node:path'
const root=resolve(import.meta.dirname,'..'),require=createRequire(resolve(root,'frontend/package.json'))
const {parse:parseSfc}=require('@vue/compiler-sfc'),{parse}=require('@vue/compiler-dom')
const apply=process.argv.includes('--apply'),report=[]
function files(dir){return readdirSync(dir,{withFileTypes:true}).flatMap(entry=>entry.isDirectory()?files(resolve(dir,entry.name)):entry.name.endsWith('.vue')?[resolve(dir,entry.name)]:[])}
function textOnly(node){return (node.children||[]).every(child=>[2,3,5].includes(child.type)||child.type===1&&['span','strong','b','small','br','code','em','a'].includes(child.tag)&&!child.props.some(p=>p.type===7&&['on','model'].includes(p.name))&&textOnly(child))}
function infoAlert(node){return node.tag==='el-alert'&&node.props.some(p=>p.type===6&&p.name==='type'&&p.value?.content==='info')&&!node.props.some(p=>p.type===7&&p.arg?.content==='type')&&textOnly(node)}
function explanatory(node){
 const klass=node.props.find(p=>p.type===6&&p.name==='class')?.value?.content||''
 const named=klass.split(/\s+/).some(c=>/(?:^|[-_])(hint|help|tip|note)$/.test(c))
 const text=node.loc.source.replace(/<[^>]*>/g,'').trim()
 const plain=node.tag==='p'&&!klass&&text.length>=35&&/支持|点击|填写|选择|系统|说明|注意|请先|保存|统计|默认|规则|提交/.test(text)&&!node.children.some(child=>child.type===5)&&!/[郑重承诺保证]/.test(text.slice(0,2))
 return ['p','small','div'].includes(node.tag)&&(named||plain)&&textOnly(node)&&!node.props.some(p=>p.type===7&&['if','else','else-if','for','show'].includes(p.name))
}
for(const file of files(resolve(root,'frontend/src'))){
 if(/CollapsibleHint|Help\.vue$|HelpDialog\.vue$|ProjectOperationHelp\.vue$|SavedDataConflict|ReportDraftConflict|Unsaved/.test(file))continue
 const source=readFileSync(file,'utf8'),template=parseSfc(source).descriptor.template
 if(!template||!/<el-alert|(?:hint|note|tip|help)/.test(template.content))continue
 const ast=parse(template.content),changes=[]
 function visit(node,inDisclosure=false){
  if(node.type!==1){for(const child of node.children||[])visit(child,inDisclosure);return}
  const disclosed=inDisclosure||['details','el-collapse-item','CollapsibleHint','HelpScreenshotGallery'].includes(node.tag)
  if(!disclosed&&(infoAlert(node)||explanatory(node))){
   const start=node.loc.start.offset,end=node.loc.end.offset
   let content=template.content.slice(start,end),directives=''
   for(const prop of node.props.filter(p=>p.type===7&&['if','else','else-if','for','show'].includes(p.name)||p.type===7&&p.name==='bind'&&p.arg?.content==='key').sort((a,b)=>b.loc.start.offset-a.loc.start.offset)){
    directives=' '+prop.loc.source+directives;content=content.slice(0,prop.loc.start.offset-start)+content.slice(prop.loc.end.offset-start)
   }
   changes.push({start,end,value:`<CollapsibleHint${directives}>${content}</CollapsibleHint>`,kind:node.tag});return
  }
  for(const child of node.children||[])visit(child,disclosed)
 }
 visit(ast)
 if(!changes.length)continue
 report.push({file:relative(root,file).replaceAll('\\','/'),count:changes.length})
 if(apply){
  let output=template.content
  for(const item of changes.sort((a,b)=>b.start-a.start))output=output.slice(0,item.start)+item.value+output.slice(item.end)
  let result=source.slice(0,template.loc.start.offset)+output+source.slice(template.loc.end.offset)
  const script=/<script\s+setup[^>]*>/.exec(result)
  if(script&&!/import\s+CollapsibleHint\s+from/.test(result))result=result.slice(0,script.index+script[0].length)+"\nimport CollapsibleHint from '@/components/common/CollapsibleHint.vue'\n"+result.slice(script.index+script[0].length)
  else if(script){}
  else throw Error('请手动接入非setup组件：'+file)
  writeFileSync(file,result)
 }
}
console.log(JSON.stringify({applied:apply,files:report.length,hints:report.reduce((sum,item)=>sum+item.count,0),items:report},null,2))
