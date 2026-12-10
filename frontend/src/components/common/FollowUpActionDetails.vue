<template>
  <el-popover trigger="click" placement="left" :width="760" :title="owner?'主负责人及下级负责人':'客户跟进行动详情'" popper-class="follow-up-action-details-popover" @show="load">
    <template #reference><el-button link type="primary"><slot>{{owner?'查看负责人':'查看行动详情'}}</slot></el-button></template>
    <div v-loading="loading" class="follow-up-action-details">
      <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
      <template v-if="data">
        <el-tree v-if="owner" :data="tree" node-key="id" default-expand-all :expand-on-click-node="false"><template #default="{data:node}"><span class="node-label">{{node.label}}</span></template></el-tree>
        <el-descriptions v-else :column="2" border size="small">
          <el-descriptions-item label="行动名称">{{data.action_name||'-'}}</el-descriptions-item>
          <el-descriptions-item label="行动日期">{{dateText(data.action_date)}}</el-descriptions-item>
          <el-descriptions-item label="主负责人">{{data.responsible_name||'-'}}</el-descriptions-item>
          <el-descriptions-item label="客户数量">{{data.items.length}}</el-descriptions-item>
          <el-descriptions-item label="行动说明" :span="2"><ScreenshotText :text="data.action_description||'-'" /></el-descriptions-item>
        </el-descriptions>
      </template>
    </div>
  </el-popover>
</template>
<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import api from '@/api'
import ScreenshotText from './ScreenshotText.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({actionId:String,owner:Boolean})
const data=ref(null),loading=ref(false),error=ref('')
let request
const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
const tree=computed(()=>{const nodes=data.value?.plan?.nodes||[];return [{id:'primary',label:'主负责人：'+(data.value?.responsible_name||'-'),children:nodes.filter(node=>!node.parent_id).map(node=>({id:node.id,label:'二级负责人：'+node.name,children:nodes.filter(child=>child.parent_id===node.id).map(child=>({id:child.id,label:'三级负责人：'+child.name}))}))}]})
async function load(){request?.abort();const current=request=new AbortController();loading.value=true;error.value='';data.value=null
  try{const value=await api.get('/clients/follow-up-actions/'+props.actionId,{signal:current.signal});if(!current.signal.aborted)data.value=value}
  catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取行动详情失败')}
  finally{if(!current.signal.aborted)loading.value=false}
}
onBeforeUnmount(()=>request?.abort())
</script>
<style scoped>.follow-up-action-details{max-height:560px;overflow-y:auto;overflow-wrap:anywhere}.node-label{white-space:normal;line-height:1.6}:deep(.el-tree-node__content){height:auto;min-height:32px}</style>
<style>.follow-up-action-details-popover{max-width:calc(100vw - 32px)}</style>
