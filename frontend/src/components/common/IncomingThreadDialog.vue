<template>
    <DraggableFormDialog v-model="threadVisible" :title="merged ? '内部财务群 · 进账子会话' : '进账子会话'"
      :fullscreen="merged" :width="merged ? 'min(1320px, calc(100vw - 32px))' : 'min(600px, calc(100vw - 32px))'"
      top="5vh" append-to-body destroy-on-close help-scope="none" :close-on-click-modal="false">
      <div v-if="threadVisible" class="single-thread" :class="{'merged-thread':merged}">
        <section v-if="merged" class="finance-group">
          <div class="finance-group-tools">
            <strong>内部财务群</strong>
            <FinanceThreadList :room="thread.room" :open-thread="selectThread"/>
          </div>
          <DiscussionConversation active :project-id="thread.room" :room-title="financeRoom"
            :target-message-id="String(thread.message)" :open-thread="selectThread"/>
        </section>
        <FinanceThreadPane :key="thread.message" active :room="thread.room" :target="target" :seq="seq"
          :standalone="merged ? undefined : thread" :embedded="true" @open-group="merged=true" @close="threadVisible=false"/>
      </div>
    </DraggableFormDialog>
</template>
<script setup>
import {defineAsyncComponent,onBeforeUnmount,ref} from 'vue'
import {ElMessage} from 'element-plus'
import DraggableFormDialog from './DraggableFormDialog.vue'
import api from '@/api'
import {financeRoom} from '@/utils/financeThreads'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const FinanceThreadPane=defineAsyncComponent(()=>import('../chat/FinanceThreadPane.vue'))
const FinanceThreadList=defineAsyncComponent(()=>import('../chat/FinanceThreadList.vue'))
const DiscussionConversation=defineAsyncComponent(()=>import('../chat/DiscussionConversation.vue'))
const threadVisible=ref(false),thread=ref(null)
const merged=ref(false),target=ref(''),seq=ref(0)
let locating
function show(result){
  locating?.abort()
  merged.value=false
  target.value=String(result.message)
  thread.value=result
  threadVisible.value=true
}
async function openThread(row){
  locating?.abort()
  const controller=locating=new AbortController()
  try{
    const result=await api.get('/incoming-threads/locate/'+row.thread_ref,{params:{uid:row.receipt},signal:controller.signal})
    if(controller.signal.aborted)return
    show({...result,ref:row.thread_ref,uid:row.receipt})
  }catch(e){if(!controller.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'无法打开子会话'))}
}
function selectThread(room,id){
  if(String(room)!==String(thread.value.room))return
  target.value=String(id)
  seq.value++
}
onBeforeUnmount(()=>locating?.abort())
defineExpose({open:openThread,show})
</script>
<style scoped>
.single-thread{display:flex;height:min(720px,calc(85vh - 96px));min-height:0}
.single-thread:not(.merged-thread):has(> .pane-collapsed){height:40px}
.merged-thread{height:calc(85dvh - 96px);overflow:hidden}
.finance-group{display:flex;flex-direction:column;flex:1;min-width:0;overflow:hidden}
.finance-group-tools{display:flex;align-items:center;justify-content:space-between;padding:4px 12px;background:#f2f8ff}
.finance-group :deep(.discussion-chat){flex:1;min-width:0;min-height:0;overflow:hidden}
</style>
