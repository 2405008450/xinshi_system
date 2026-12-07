import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {computed,effectScope,nextTick,reactive,ref,watch} from 'vue'

const source=readFileSync(new URL('../src/components/chat/ChatProjectEntry.vue',import.meta.url),'utf8')
const resolution=source.slice(source.indexOf("const linkedProjectId="),source.indexOf('function openAiHistory'))
function setup(initial,request){
 const scope=effectScope(),props=reactive(initial)
 const result=scope.run(()=>new Function('props','computed','ref','watch','onBeforeUnmount','loadChatProjectContext','chatRequest','editRequest','aiVisible','source','progressProjectId','trialsProjectId','projectMenu','setTimeout','clearTimeout',resolution+';return {annotationProjectId}')(
  props,computed,ref,watch,()=>{},(_key,load)=>load(),request,ref(0),ref(false),ref(null),ref(''),ref(''),ref(null),(fn)=>{fn();return 1},()=>{}))
 return {props,...result,stop:()=>scope.stop()}
}
test('标注会话直接保留项目入口，普通笔译不误显示标注操作',()=>{
 const state=setup({projectType:'annotation',projectId:'annotation-a'},()=>assert.fail('直接标注无需查询关联'))
 assert.equal(state.annotationProjectId.value,'annotation-a')
 state.stop()
 const translation=setup({projectType:'translation',projectId:'translation-a'},()=>assert.fail('不查询无关项目'))
 assert.equal(translation.annotationProjectId.value,'')
 translation.stop()
})
test('关联讨论群使用真实标注项目 ID，切换会话后忽略旧关联响应',async()=>{
 let resolveOld
 const state=setup({projectType:'discussion',projectId:'room-a'},()=>new Promise(resolve=>{resolveOld=resolve}))
 assert.equal(state.annotationProjectId.value,'')
 state.props.projectType='annotation';state.props.projectId='annotation-b'
 await nextTick()
 resolveOld({project:{type:'annotation',id:'annotation-old'}})
 await nextTick();await nextTick()
 assert.equal(state.annotationProjectId.value,'annotation-b')
 state.stop()
 const linked=setup({projectType:'discussion',projectId:'room-b'},async()=>({project:{type:'annotation',id:'annotation-real'}}))
 await nextTick();await nextTick()
 assert.equal(linked.annotationProjectId.value,'annotation-real')
 linked.stop()
})
