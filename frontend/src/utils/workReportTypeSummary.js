import {rowTypes,projectTypes} from './workReportForm.js'

// 旧报告里晚餐可能是“其他项目”的自定义名称，也可能已保存为项目二级分类。
// 只修正分类路径，避免误判具体任务中提到晚餐的正常项目。
const dinnerTypes=new Set(['吃晚饭','吃晚餐','用晚餐','晚餐'])
function displayType(type,item){
  const parts=type.split(/::|\s*[／/]\s*/).map(part=>part.trim())
  if(parts[0]==='项目工作')parts.shift()
  if(parts[0]==='其他项目'){
    parts.shift()
    if(!parts.length)parts.push(item.display_metadata?.custom_project_type?.trim())
  }
  const name=parts[0]
  if(!dinnerTypes.has(name))return type
  return ['其他类型',name,...parts.slice(1)].join('::')
}

export function reportDisplayTypes(item,types=item.display_metadata?.report_types){
  const values=types?.filter(Boolean)
  return [...new Set((values?.length ? values : [item.task_type || '未分类']).map(type=>displayType(type,item)))]
}

function typesFor(item){
  let types=rowTypes(item)
  if(!Array.isArray(item.display_metadata?.report_types)&&types[0]==='非项目工作'&&item.task_type)types=[item.task_type]
  return reportDisplayTypes(item,types)
}
const minutesFor=item=>Number.isFinite(Number(item.duration_minutes))?Math.max(0,Number(item.duration_minutes)):0
// 报告总览的项目范围比表单的“项目工作”选项更窄。多选时按原始记录只计一次。
const countedProjects=new Set(['笔译项目','口译项目','标注项目','招聘项目','开发/AI项目','其他项目'])
export function reportWorkTotals(items=[]){
  const project={label:'项目',minutes:0,records:[]}
  const other={label:'非项目',minutes:0,records:[]}
  items.forEach((item,index)=>{
    const types=typesFor(item)
    const selected=types.some(type=>{
      const parts=type.split(/::|\s*[／/]\s*/)
      return countedProjects.has(parts[0]==='项目工作'?parts[1]:parts[0])
    })
    const group=selected?project:other
    group.minutes+=minutesFor(item)
    group.records.push({item,number:index+1})
  })
  return [project,other]
}
const compareTypes=(a,b)=>a.localeCompare(b,'zh-CN')
const compareParents=(a,b)=>Number(b==='项目工作')-Number(a==='项目工作')||compareTypes(a,b)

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

function addTask(tasks,item,minutes,record){
  const key=JSON.stringify([item.display_metadata?.project_id||'',item.display_metadata?.order_no||'',item.task_name||'',String(item.progress_content||'').trim()])
  if(!tasks.has(key))tasks.set(key,{key,name:item.task_name||'非项目任务',content:item.progress_content||'',minutes:0,count:0,records:[]})
  const task=tasks.get(key)
  task.records.push(record)
  task.minutes+=minutes;task.count++
}

export function summarizeReportTypes(items=[]){
 const roots=new Map()
 const ensure=(map,type)=>{if(!map.has(type))map.set(type,{type,label:type,minutes:0,tasks:new Map(),nodes:new Map()});return map.get(type)}
 for(const item of items){
  const touched=new Set()
  const paths=typesFor(item).map(type=>{
   const {parent,child,third,fourth,fifth}=categoryFor(type,item)
   return [parent,child,third,fourth,fifth].filter(Boolean)
  })
  const record={item,categories:[...new Set(paths.map(path=>path.join(' / ')))]}
  for(const path of paths){
   let map=roots
   for(let depth=0;depth<path.length;depth++){
    const node=ensure(map,path[depth]),key=JSON.stringify(path.slice(0,depth+1))
    if(!touched.has(key)){node.minutes+=minutesFor(item);addTask(node.tasks,item,minutesFor(item),record);touched.add(key)}
    map=node.nodes
   }
  }
 }
 const serialize=(map,depth=0)=>[...map.values()].sort((a,b)=>depth===0?compareParents(a.type,b.type):compareTypes(a.type,b.type)).map(({nodes,...node})=>({...node,tasks:[...node.tasks.values()],[['children','grandchildren','fourth_children','fifth_children'][depth]||'children']:serialize(nodes,depth+1)}))
 const groups=serialize(roots)
 // 按分类表首次出现的顺序编号。合并行保留各条记录的编号，多选时共用同一条记录。
 let number=0
 for(const group of groups){
  for(const child of group.children){
   for(const task of child.tasks){
    for(const record of task.records) record.number ??= ++number
    task.numbers=task.records.map(record=>record.number).join('、')
    task.multiple=task.records.filter(record=>record.categories.length>1)
   }
  }
 }
 return groups
}

export function categoryNumber(number){
 const digits='零一二三四五六七八九'
 if(number<10)return digits[number]
 if(number>=100)return String(number)
 return (number<20?'':digits[Math.floor(number/10)])+'十'+(number%10?digits[number%10]:'')
}

export function reportItemsSortedByType(items=[]){
  const category=item=>categoryFor(typesFor(item)[0]||'未分类',item)
  return items.map((item,index)=>({item,index})).sort((a,b)=>{
    const left=category(a.item),right=category(b.item)
    return compareParents(left.parent,right.parent)||compareTypes(left.child,right.child)||compareTypes(left.third||'',right.third||'')||compareTypes(left.fourth||'',right.fourth||'')||compareTypes(left.fifth||'',right.fifth||'')||a.index-b.index
  })
}
