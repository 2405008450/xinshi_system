import {categoryValue,rowTypes,retiredReportType} from './workReportForm.js'
import {matchesSearchFields} from './searchMatching.js'
export function flattenReportTypes(categories,rows=[]){
 const result=new Map()
 for(const [parent,names] of Object.entries(categories||{})){
  if(retiredReportType(parent))continue
  const base=parent.split('::')
  if(base.length===1&&!names.length)result.set(parent,{value:parent,path:[parent],label:parent})
  for(const name of names){const path=[...base,name];const value=path.length===2?categoryValue(...path):path.join('::');if(!retiredReportType(value))result.set(value,{value,path,label:path.join(' / ')})}
 }
 for(const row of rows)for(const value of rowTypes(row))if(!result.has(value)){
  const path=value.includes('::')?value.split('::'):categories?.['项目工作']?.includes(value)?['项目工作',value]:[value]
  result.set(value,{value,path,label:path.join(' / '),historical:true,retired:retiredReportType(value)})
 }
 return [...result.values()]
}
export const filterReportTypes=(options,keyword)=>options.filter(option=>matchesSearchFields(option.path,keyword))
export function buildReportTypeTree(options){
 const roots=[]
 for(const option of options){
  let siblings=roots
  option.path.forEach((label,index)=>{
   const path=option.path.slice(0,index+1),key=JSON.stringify(path)
   let node=siblings.find(item=>item.key===key)
   if(!node){node={key,label,path,value:null,children:[]};siblings.push(node)}
   if(index===option.path.length-1)node.value=option.value
   siblings=node.children
  })
 }
 return roots
}
export function reportTypeSelectionError(values){
 const paths=values.map(value=>value.split('::'))
 const client=paths.filter(path=>path[0]==='客户与销售'&&path[1]==='客户拓展与联系人维护')
 if(client.some(path=>path[2]==='店铺运营与咨询转接')&&client.some(path=>path[2]&&path[2]!=='店铺运营与咨询转接'))return '店铺运营与咨询转接须单独选择，不能与该分类下其他三级混选'
 const communication=paths.filter(path=>path[0]==='沟通与协作')
 const channels=['邮件查看/回复','钉钉/企微/微信沟通','系统群聊沟通','电话沟通','口头沟通']
 if(new Set(communication.map(path=>path[1])).size>1&&communication.some(path=>!channels.includes(path[1])))return '沟通与协作仅邮件、即时消息、系统群聊、电话、口头这五种二级支持互相多选；问题协调等请另行填写'
 return ''
}
