import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
const source=readFileSync(new URL('../src/components/chat/ChatConversationManagers.vue',import.meta.url),'utf8').match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\r?\n/gm,'')
function create(props,request=async()=>({project:null})){
 return runInNewContext(`${source};({resolve,target,error})`,{
  defineProps:()=>props,defineEmits:()=>()=>{},ref:value=>({value}),watch(){},onBeforeUnmount(){},
  loadChatProjectContext:(_key,load)=>load(),chatRequest:request,
 })
}
test('直接标注使用本订单，关联群使用源项目ID，普通群不显示经理操作',async()=>{
 const direct=create({projectType:'annotation',projectId:'order-a',active:true},()=>assert.fail('直接项目无需解析'))
 await direct.resolve();assert.equal(direct.target.value.id,'order-a')
 const linked=create({projectType:'discussion',projectId:'room-a',active:true},async()=>({project:{type:'annotation',id:'order-b'}}))
 await linked.resolve();assert.equal(linked.target.value.id,'order-b')
 const normal=create({projectType:'discussion',projectId:'room-normal',active:true})
 await normal.resolve();assert.equal(normal.target.value,null)
})
test('切换会话后旧响应不能把另一订单的经理入口带回来',async()=>{
 const props={projectType:'discussion',projectId:'room-a',active:true},pending=[]
 const h=create(props,()=>new Promise(resolve=>pending.push(resolve)))
 const old=h.resolve();props.projectId='room-b';const latest=h.resolve()
 pending[1]({project:{type:'annotation',id:'order-b'}});await latest
 pending[0]({project:{type:'annotation',id:'order-a'}});await old
 assert.equal(h.target.value.id,'order-b')
})
