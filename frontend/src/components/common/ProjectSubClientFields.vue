<template>
  <el-row :gutter="16" class="project-sub-client-row">
    <el-col :xs="24" :sm="10" :md="8">
      <el-form-item label="子客户简称" prop="subClientShortName">
        <ClientShortNameInput :model-value="project.subClientShortName || ''" :full-name="project.subClientName || ''"
          :parent-client-id="project.clientId || ''" upper-sub-id="" :disabled="!project.clientId"
          placeholder="选择或输入子客户简称"
          @update:model-value="inputShortName" @update:full-name="value=>emit('change',{subClientName:value})"
          @select="select" />
      </el-form-item>
    </el-col>
    <el-col :xs="24" :sm="14" :md="16">
      <el-form-item label="子客户全称" prop="subClientName">
        <div class="sub-client-full">
          <el-input :model-value="project.subClientName || ''" :disabled="!project.clientId"
            maxlength="255" placeholder="输入子客户全称（选填）" @update:model-value="inputFullName" />
          <el-button :disabled="!canEditSecond" @click="openSecond">二级子客户</el-button>
        </div>
      </el-form-item>
    </el-col>
  </el-row>
  <div class="project-sub-client-hint">
    <el-button v-if="firstLevel.length > 1" link type="primary" @click="pickerOpen=true">选择子客户（{{ firstLevel.length }}）</el-button>
    <el-tag v-if="project.secondSubClientShortName" closable @close="clearSecond">二级子客户 · {{ project.secondSubClientShortName }}</el-tag>
    <span v-if="loadError" role="alert">{{ loadError }} <el-button link type="primary" @click="retry++">重试</el-button></span>
    <span v-else-if="loading">正在读取子客户…</span>
    <span v-else>{{ project.clientId ? '新增子客户随项目保存到客户管理。选择或填写一级子客户后，可添加二级子客户。' : '请先选择母客户，再选择或填写子客户。' }}</span>
  </div>
  <DraggableFormDialog v-model="pickerOpen" title="选择子客户" width="min(700px, calc(100vw - 32px))"
    top="10vh" append-to-body destroy-on-close class="project-child-picker">
    <p class="picker-context">{{ project.clientShortName }} · 请选择一家一级子客户</p>
    <el-table :data="firstLevel" row-key="id" size="small" border max-height="min(52vh, 480px)" @row-click="select">
      <el-table-column prop="sub_client_code" label="子客户编号" min-width="155" />
      <el-table-column prop="client_short_name" label="子客户简称" min-width="110" />
      <el-table-column prop="client_name" label="子客户全称" min-width="155" />
      <el-table-column width="75" label="操作" fixed="right">
        <template #default="{row}">
          <el-button link type="primary" @click.stop="select(row)">{{ row.id===project.subClientId ? '已选' : '选择' }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <template #footer><el-button @click="pickerOpen=false">取消</el-button></template>
  </DraggableFormDialog>
  <DraggableFormDialog v-model="secondOpen" title="二级子客户" width="min(530px, calc(100vw - 32px))"
    top="12vh" append-to-body destroy-on-close class="project-child-picker" :close-on-click-modal="false">
    <p class="picker-context">上级子客户　{{ project.subClientShortName || project.subClientName }}</p>
    <AppForm :model="draft" @submit.prevent="confirmSecond">
      <el-form-item label="二级子客户简称" prop="name">
        <el-autocomplete v-model="draft.name" value-key="client_short_name" :fetch-suggestions="suggestSecond"
          clearable maxlength="100" placeholder="选择已有或输入新简称" style="width:100%"
          @input="draft.id=''" @select="row=>{draft.id=row.id;draft.name=row.client_short_name}" >
          <template #default="{item}">{{ item.client_short_name }} · {{ item.sub_client_code }}</template>
        </el-autocomplete>
      </el-form-item>
      <small>每个项目只关联一家。新简称随项目保存，可在客户管理中补充资料。清空后确定可取消二级关联。</small>
    </AppForm>
    <template #footer>
      <el-button @click="secondOpen=false">取消</el-button>
      <el-button type="primary" @click="confirmSecond">确定</el-button>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed, reactive, ref, watch} from 'vue'
import {ElMessage} from 'element-plus'
import {getClient} from '@/api/clients'
import {matchesSearchFields} from '@/utils/searchMatching'
import ClientShortNameInput from './ClientShortNameInput.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import AppForm from './AppForm.vue'

const props=defineProps({project:{type:Object,required:true},active:{type:Boolean,default:true}})
const emit=defineEmits(['change'])
const children=ref([]), pickerOpen=ref(false), secondOpen=ref(false)
const loading=ref(false), loadError=ref(''), retry=ref(0)
const firstLevel=computed(()=>children.value.filter(row=>!row.parent_sub_client_id))
const secondLevel=computed(()=>children.value.filter(row=>row.parent_sub_client_id && row.parent_sub_client_id===props.project.subClientId))
const draft=reactive({id:'',name:''})
const canEditSecond=computed(()=>Boolean(props.project.clientId && (props.project.subClientId
  || props.project.subClientShortName?.trim() || props.project.subClientName?.trim())))
const emptySecond={secondSubClientShortName:'',secondSubClientId:''}
function inputShortName(value){
  emit('change',{subClientShortName:value,subClientId:'',subClientCode:'',...emptySecond,
    ...(!value || props.project.subClientId ? {subClientName:''} : {})})
}
function inputFullName(value){
  emit('change',{subClientName:value,...(value!==props.project.subClientName?{subClientId:'',subClientCode:'',...emptySecond}:{})})
}
function firstFields(row){
  return {subClientId:row.id,subClientShortName:row.client_short_name||'',subClientName:row.client_name||'',subClientCode:row.sub_client_code||''}
}
function select(row){
  pickerOpen.value=false
  emit('change',{...firstFields(row),...(props.project.subClientId!==row.id?emptySecond:{})})
}
function openSecond(){
  draft.id=props.project.secondSubClientId || ''
  draft.name=props.project.secondSubClientShortName || ''
  secondOpen.value=true
}
function suggestSecond(query,callback){
  callback(secondLevel.value.filter(row=>matchesSearchFields([row.client_short_name,row.client_name,row.sub_client_code],query)))
}
function clearSecond(){emit('change',{...emptySecond})}
function confirmSecond(){
  const name=draft.name.trim()
  const matches=secondLevel.value.filter(row=>row.client_short_name?.trim().toLowerCase()===name.toLowerCase())
  const selected=matches.find(row=>row.id===draft.id) || (matches.length===1 ? matches[0] : null)
  if(matches.length>1 && !selected) return ElMessage.warning('存在同名二级子客户，请从下拉中按编号选择')
  emit('change',{secondSubClientShortName:selected?.client_short_name||name,secondSubClientId:selected?.id||''})
  secondOpen.value=false
}
let subClientRequestId=0
watch(()=>[props.active,props.project.clientId,props.project.id,props.project.subClientId,retry.value],
  async ([active,clientId,projectId,subId],previous,cleanup)=>{
    const requestId = ++subClientRequestId
    const [wasActive,priorClient,priorProject]=previous || []
    const changed=clientId!==priorClient || projectId!==priorProject || active!==wasActive
    if(changed){
      children.value=[]
      pickerOpen.value=false
      secondOpen.value=false
    }
    loading.value=false
    loadError.value=''
    if(!active || !clientId)return
    if(!changed && retry.value===previous?.[4] && (!subId || firstLevel.value.some(row=>row.id===subId)))return
    const request=new AbortController()
    cleanup(()=>request.abort())
    loading.value=true
    try{
      const parent=await getClient(clientId,{signal:request.signal})
      if(request.signal.aborted || requestId!==subClientRequestId)return
      children.value=parent.sub_clients || []
      const current=props.project
      if(subId){
        const selected=children.value.find(row=>row.id===subId)
        if(!selected) return
        const parentId=selected.parent_sub_client_id
        const upper=parentId ? firstLevel.value.find(row=>row.id===parentId) : selected
        if(!upper)return
        const fullKey=Object.hasOwn(current,'clientFullName')?'clientFullName':'clientName'
        emit('change',{...firstFields(upper),
          ...(parentId?{secondSubClientShortName:selected.client_short_name,secondSubClientId:selected.id}:{}),
          clientShortName:parent.client_short_name||'', [fullKey]:parent.client_name||'',clientCode:parent.client_code||''})
      }else if(!projectId && !current.parentProjectId && !current.subClientShortName && !current.subClientName){
        if(firstLevel.value.length===1)select(firstLevel.value[0])
        else if(firstLevel.value.length>1)pickerOpen.value=true
      }
    }catch{
      if(!request.signal.aborted && requestId===subClientRequestId) loadError.value='子客户读取失败，已保留当前填写内容。'
    }finally{
      if(requestId===subClientRequestId) loading.value=false
    }
  },{immediate:true})
</script>
<style scoped>
.sub-client-full{display:flex;gap:10px;width:100%;min-width:0}
.sub-client-full .el-input{flex:1;min-width:0}
.project-sub-client-hint{display:flex;align-items:center;flex-wrap:wrap;gap:8px;color:var(--el-text-color-secondary);font-size:13px;margin:-4px 0 12px;line-height:1.5}
.picker-context{margin:0 0 12px;overflow-wrap:anywhere}
:global(.project-child-picker){max-height:88vh;display:flex;flex-direction:column;overflow:hidden}
:global(.el-dialog.draggable-form-dialog.project-child-picker:not(.is-fullscreen)){max-width:calc(100vw - 32px)!important}
:global(.project-child-picker .el-dialog__body){min-height:0;overflow:auto}
:global(.project-child-picker .el-dialog__header),:global(.project-child-picker .el-dialog__footer){flex:none}
:global(.project-child-picker .el-table__row){cursor:pointer}
@media(max-width:760px){.sub-client-full{flex-wrap:wrap}.sub-client-full .el-input{flex-basis:100%}}
</style>
