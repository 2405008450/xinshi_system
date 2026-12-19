import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const page = readFileSync(new URL('../src/views/project/AnnotationProjects.vue',import.meta.url),'utf8')
const submit = page.slice(page.indexOf('const handleSubmit='),page.indexOf('const setProjectStatusSaving='))
const actions = Object.fromEntries([...page.matchAll(/@click="(handleSubmit\([^"]*\))">([^<]+)<\/el-button>/g)]
  .map(([,action,label])=>[label,action]))

function scenario({edit=false,choice=true}={}){
  const created=[],updated=[],sent=[]
  const ref=value=>({value})
  const context={
    nextTick:async()=>{},editorTab:ref('form'),contractBusy:ref(false),submitLoading:ref(false),submitLocked:false,
    form:{id:edit?'existing':'',projectName:'测试项目',priceItems:[]},
    formRef:ref({validate:async()=>true,applyServerErrors:error=>{throw error}}),
    materialEditorRef:ref({validate:()=>true,changes:()=>({}),saved(){}}),
    taskImagesRef:ref({validate:()=>true}),buildPayload:()=>({roleAssignments:[]}),
    creationDeliveryRef:ref({request:async()=>choice===null?null:{sendToChat:choice,userIds:['default']}}),
    chatAudience:ref(['user:extra','all']),managerEditBaseline:ref(null),
    localStorage:{getItem:()=> 'owner'},managerChanges:()=>[],
    annotationApi:{
      createAnnotationProject:async data=>{created.push(data);return {id:'new'}},
      updateAnnotationProject:async id=>{updated.push(id);return {id}},
    },
    sendConversation:async(...args)=>sent.push(args),detailCache:{},dialogVisible:ref(true),
    requireReport(){},clearDraft(){},fetchData(){},ElMessage:{success(){}},
  }
  const run=runInNewContext(submit+'\n;({'+Object.entries(actions).map(([label,action])=>
    JSON.stringify(label)+':()=>'+action).join(',')+'})',context)
  return {run,created,updated,sent}
}

for(const label of ['保存','保存并发送会话','（紧急）项目预告知']){
  test(label+' 新增时连点也只通过创建接口发送一次', async()=>{
    const {run,created,sent}=scenario()
    await Promise.all([run[label](),run[label]()])
    assert.equal(created.length,1)
    assert.deepEqual(sent,[])
    const delivery=created[0].chatDelivery
    assert.equal(delivery.sendToChat,true)
    assert.equal(delivery.emergencyNotice,label.includes('紧急'))
    assert.equal(delivery.includeProjectRecipients,label!=='保存')
    assert.deepEqual([...delivery.userIds],['default'])
    assert.deepEqual([...delivery.audience],['user:extra','all'])
  })

  test(label+' 遵循最终的仅保存和取消选择',async()=>{
    for(const choice of [false,null]){
      const {run,created,sent}=scenario({choice})
      await run[label]()
      assert.equal(created.length,choice===null?0:1)
      if(created.length)assert.equal(created[0].chatDelivery.sendToChat,false)
      assert.deepEqual(sent,[])
    }
  })

  test(label+' 编辑已有项目时按按钮决定是否另行发送',async()=>{
    const {run,updated,sent}=scenario({edit:true})
    await run[label]()
    assert.deepEqual(updated,['existing'])
    assert.deepEqual(sent,label==='保存'?[]:[['existing',label.includes('紧急')]])
  })
}
