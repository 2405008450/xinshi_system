<template>
  <el-button link type="primary" title="只读查看整张流水截图" :loading="loading" @click.stop="preview">
    {{compact?row.image.slice(0,8):'查看流水截图'}}{{line>0?' · 第 '+line+' 行':''}}
  </el-button>
  <ElImageViewer v-if="original" teleported :url-list="[original]" :infinite="false" @close="close"/>
</template>

<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import {ElImageViewer,ElMessage} from 'element-plus'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'

const props=defineProps({row:{type:Object,required:true},compact:Boolean})
const emit=defineEmits(['viewing'])
const line=computed(()=>props.row.boc_evidence?.time_line||props.row.source_line||props.row.line)
const original=ref(''),loading=ref(false)
let request
function close(){
  request?.abort()
  loading.value=false
  if(original.value){
    URL.revokeObjectURL(original.value)
    emit('viewing',false)
  }
  original.value=''
}
watch(()=>[props.row.receipt,props.row.image,props.row.line,props.row.manager_id].join('/'),close)
onBeforeUnmount(close)
async function preview(){
  close()
  const {receipt,image,line,manager_id}=props.row
  const controller=request=new AbortController()
  loading.value=true
  try{
    const config={responseType:'blob',signal:controller.signal,timeout:60000}
    const result=manager_id
      ?await api.get(`/incoming-assignments/${receipt}/${image}/${line}/original`,{...config,params:{manager_id}})
      :await api.get('/editor-screenshots/'+image,{...config,screenshotIds:[image]})
    if(controller.signal.aborted)return
    const blob=result.data??result
    if(!blob.type?.startsWith('image/'))throw new Error('原截图不可用')
    original.value=URL.createObjectURL(blob)
    emit('viewing',true)
  }catch(e){
    if(!controller.signal.aborted)ElMessage.error(getLocalizedErrorMessage(e,'无法读取该笔流水原图'))
  }finally{
    if(request===controller)loading.value=false
  }
}
</script>
