<template>
  <el-row :gutter="16">
    <el-col :xs="24" :md="12">
      <el-form-item label="子客户简称" prop="subClientShortName">
        <ClientShortNameInput :model-value="project.subClientShortName || ''" :full-name="project.subClientName || ''"
          :parent-client-id="project.clientId || ''" :disabled="!project.clientId"
          placeholder="选择已有子客户，或输入新子客户简称"
          @update:model-value="inputShortName" @update:full-name="value=>emit('change',{subClientName:value})"
          @select="select" />
      </el-form-item>
    </el-col>
    <el-col :xs="24" :md="12">
      <el-form-item label="子客户全称" prop="subClientName">
        <el-input :model-value="project.subClientName || ''" :disabled="!project.clientId"
          maxlength="255" placeholder="输入子客户全称（选填）" @update:model-value="inputFullName" />
      </el-form-item>
    </el-col>
  </el-row>
  <small class="project-sub-client-hint">{{project.clientId?'新增子客户随项目保存到客户管理；已有子客户可直接选择。':'请先选择母客户，再选择或填写子客户。'}}</small>
</template>
<script setup>
import {watch} from 'vue'
import {getClient} from '@/api/clients'
import ClientShortNameInput from './ClientShortNameInput.vue'
const props=defineProps({project:{type:Object,required:true}})
const emit=defineEmits(['change'])
function inputShortName(value){
  emit('change',{subClientShortName:value,subClientId:'',...(!value?{subClientName:''}:{})})
}
function inputFullName(value){
  emit('change',{subClientName:value,...(value!==props.project.subClientName?{subClientId:''}:{})})
}
function select(row){
  emit('change',{subClientId:row.id,subClientShortName:row.client_short_name||'',subClientName:row.client_name||''})
}
watch(()=>[props.project.clientId,props.project.subClientId],async([clientId,subId],previous,cleanup)=>{
  if(previous?.[0] && previous[0]!==clientId && !subId){
    emit('change',{subClientShortName:'',subClientName:''})
  }
  if(!clientId||!subId)return
  const request=new AbortController()
  cleanup(()=>request.abort())
  try{
    const parent=await getClient(clientId,{signal:request.signal})
    if(request.signal.aborted)return
    const child=parent.sub_clients?.find(row=>row.id===subId)
    if(child){
      const fullKey=Object.hasOwn(props.project,'clientFullName')?'clientFullName':'clientName'
      emit('change',{
        subClientShortName:child.client_short_name||'',subClientName:child.client_name||'',
        clientShortName:parent.client_short_name||'', [fullKey]:parent.client_name||'',
        clientCode:parent.client_code||'',
      })
    }
  }catch{/* 保存时由服务端校验归属，保留当前填写内容。 */}
},{immediate:true})
</script>
<style scoped>
.project-sub-client-hint{display:block;color:var(--el-text-color-secondary);margin:-4px 0 12px;line-height:1.5}
</style>
