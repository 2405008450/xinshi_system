<template>
    <DraggableFormDialog v-model="threadVisible" title="进账子会话" width="min(600px, calc(100vw - 32px))"
      top="5vh" append-to-body destroy-on-close help-scope="none" :close-on-click-modal="false">
      <div v-if="threadVisible" class="single-thread">
        <FinanceThreadPane :key="thread.message" active :room="thread.room" :target="thread.message"
          :standalone="thread" @open-group="openGroup" @close="threadVisible=false"/>
      </div>
    </DraggableFormDialog>
</template>
<script setup>
import {defineAsyncComponent,onBeforeUnmount,ref} from 'vue'
import {ElMessage} from 'element-plus'
import DraggableFormDialog from './DraggableFormDialog.vue'
import api from '@/api'
import {openFinanceThread} from '@/utils/financeThreads'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const FinanceThreadPane=defineAsyncComponent(()=>import('../chat/FinanceThreadPane.vue'))
const threadVisible=ref(false),thread=ref(null)
let locating
function show(result){
  locating?.abort()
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
async function openGroup(){
  try{
    await openFinanceThread(thread.value)
    threadVisible.value=false
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'无法打开内部财务群'))}
}
onBeforeUnmount(()=>locating?.abort())
defineExpose({open:openThread,show})
</script>
<style scoped>
.single-thread{display:flex;height:min(720px,calc(85vh - 96px));min-height:0}
</style>
