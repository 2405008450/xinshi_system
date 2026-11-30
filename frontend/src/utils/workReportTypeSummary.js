import {rowTypes,projectTypes} from './workReportForm.js'

function typesFor(item){
  let types=rowTypes(item)
  if(!Array.isArray(item.display_metadata?.report_types)&&types[0]==='非项目工作'&&item.task_type)types=[item.task_type]
  return [...new Set(types)].filter(Boolean)
}
const minutesFor=item=>Number.isFinite(Number(item.duration_minutes))?Math.max(0,Number(item.duration_minutes)):0
const compareTypes=(a,b)=>a.localeCompare(b,'zh-CN')

function categoryFor(type,item){
  if(projectTypes.includes(type))return {parent:'项目工作',child:type==='其他项目'?item.display_metadata?.custom_project_type||type:type}
  const parts=type.includes('::')?type.split('::'):type.split(/\s*[／/]\s*/)
  const parent=parts.shift().trim()||'未分类'
  let child=(parts.shift()||'').trim()
  const third=(parts.shift()||'').trim()
  const fourth=(parts.shift()||'').trim()
  const fifth=parts.join(' / ').trim()
  if(child==='__custom__')child=item.display_metadata?.custom_work_types?.[parent]||'其他'
  return {parent,child:child||'未细分',third,fourth,fifth}
}

function addTask(tasks,item,minutes){
  const key=JSON.stringify([item.display_metadata?.project_id||'',item.display_metadata?.order_no||'',item.task_name||'',String(item.progress_content||'').trim()])
  if(!tasks.has(key))tasks.set(key,{key,name:item.task_name||'非项目任务',content:item.progress_content||'',minutes:0,count:0})
  const task=tasks.get(key)
  task.minutes+=minutes;task.count++
}

export function summarizeReportTypes(items=[]){
 const roots=new Map()
 const ensure=(map,type)=>{if(!map.has(type))map.set(type,{type,label:type,minutes:0,tasks:new Map(),nodes:new Map()});return map.get(type)}
 for(const item of items){
  const touched=new Set()
  for(const type of typesFor(item)){
   const {parent,child,third,fourth,fifth}=categoryFor(type,item),path=[parent,child,...(third?[third]:[]),...(fourth?[fourth]:[]),...(fifth?[fifth]:[])]
   let map=roots
   for(let depth=0;depth<path.length;depth++){
    const node=ensure(map,path[depth]),key=JSON.stringify(path.slice(0,depth+1))
    if(!touched.has(key)){node.minutes+=minutesFor(item);addTask(node.tasks,item,minutesFor(item));touched.add(key)}
    map=node.nodes
   }
  }
 }
 const serialize=(map,depth=0)=>[...map.values()].sort((a,b)=>compareTypes(a.type,b.type)).map(({nodes,...node})=>({...node,tasks:[...node.tasks.values()],[['children','grandchildren','fourth_children','fifth_children'][depth]||'children']:serialize(nodes,depth+1)}))
 return serialize(roots)
}

export function reportItemsSortedByType(items=[]){
  const category=item=>categoryFor(typesFor(item)[0]||'未分类',item)
  return items.map((item,index)=>({item,index})).sort((a,b)=>{
    const left=category(a.item),right=category(b.item)
    return compareTypes(left.parent,right.parent)||compareTypes(left.child,right.child)||compareTypes(left.third||'',right.third||'')||compareTypes(left.fourth||'',right.fourth||'')||compareTypes(left.fifth||'',right.fifth||'')||a.index-b.index
  })
}
