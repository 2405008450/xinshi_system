<template>
  <el-row :gutter="16" class="project-sub-client-row">
    <el-col :xs="24" :sm="10" :md="8">
      <el-form-item label="子客户简称" prop="subClientShortName">
        <ClientShortNameInput :model-value="project.subClientShortName || ''" :full-name="project.subClientName || ''"
          :parent-client-id="project.clientId || ''" upper-sub-id="" :disabled="!project.clientId"
          placeholder="选择或输入子客户简称"
          @update:model-value="inputShortName" @update:full-name="value=>emit('change',{subClientName:value})"
          @select="select" @change="promptTypedSecond" />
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
    <el-button v-if="firstLevel.length > 1 || (canCreate && !loading && !loadError)" link type="primary" @click="pickerOpen=true">选择子客户（{{ firstLevel.length }}）</el-button>
    <el-tag v-if="project.secondSubClientShortName" closable @close="clearSecond">二级子客户 · {{ project.secondSubClientShortName }}</el-tag>
    <span v-if="loadError" role="alert">{{ loadError }} <el-button link type="primary" @click="retry++">重试</el-button></span>
    <span v-else-if="loading">正在读取子客户…</span>
    <span v-else>{{ project.clientId ? '新增子客户随项目保存到客户管理。选择或填写一级子客户后，可添加二级子客户。' : '请先选择母客户，再选择或填写子客户。' }}</span>
  </div>
  <DraggableFormDialog v-model="pickerOpen" title="选择子客户" width="min(700px, calc(100vw - 32px))" @closed="pickerClosing=false"
    top="10vh" append-to-body destroy-on-close class="project-child-picker" :before-close="done=>{if(!creating)done()}">
    <template #usage>核对编号和名称，点击一行或“选择”即可填入一家一级子客户。需要关联二级时，在项目表单点击“二级子客户”。</template>
    <p class="picker-context">{{ project.clientShortName }} · 请选择一家一级子客户</p>
    <el-table :data="firstLevel" row-key="id" size="small" border max-height="min(52vh, 480px)" @row-click="select">
      <el-table-column prop="sub_client_code" label="子客户编号" min-width="155" />
      <!-- 选择窗口中点击简称也选中该行，避免全局简称链接打开客户管理。 -->
      <PickerNameColumn prop="client_short_name" label="子客户简称" min-width="110" />
      <el-table-column prop="client_name" label="子客户全称" min-width="155" />
      <el-table-column width="75" label="操作" fixed="right">
        <template #default="{row}">
          <el-button link type="primary" @click.stop="select(row)">{{ row.id===project.subClientId ? '已选' : '选择' }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <template #footer>
      <div class="picker-footer">
        <AppForm v-if="canCreate" ref="createForm" :model="newChild" :rules="createRules" label-position="top"
          :disabled="creating" @submit.prevent="createAndSelect">
          <el-row :gutter="12">
            <el-col :xs="24" :sm="10">
              <el-form-item label="子客户简称" prop="shortName">
                <el-input v-model="newChild.shortName" maxlength="100" placeholder="输入新子客户简称" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :sm="14">
              <el-form-item label="子客户全称" prop="fullName">
                <el-input v-model="newChild.fullName" maxlength="255" placeholder="选填，留空使用简称" />
              </el-form-item>
            </el-col>
          </el-row>
        </AppForm>
        <div class="picker-actions">
          <span v-if="canCreate">新增后立即同步到客户管理</span>
          <el-button :disabled="creating" @click="pickerOpen=false">取消</el-button>
          <el-button v-if="canCreate" type="primary" :loading="creating" @click="createAndSelect">新增并选择</el-button>
        </div>
      </div>
    </template>
  </DraggableFormDialog>
  <DraggableFormDialog v-model="secondOpen" title="二级子客户" width="min(530px, calc(100vw - 32px))"
    top="12vh" append-to-body destroy-on-close class="project-child-picker" :close-on-click-modal="false">
    <template #usage>每个项目只关联一家子客户。可选择已有简称或输入新简称，随项目保存后可在客户管理中补充资料。清空后点击“确定”可取消二级关联，保留一级。</template>
    <p class="picker-context">上级子客户　{{ project.subClientShortName || project.subClientName }}</p>
    <p v-if="isDefen && !project.secondSubClientShortName" class="second-client-prompt">已选择德氛，请选择已有二级子客户或输入新的二级子客户简称。</p>
    <AppForm :model="draft" @submit.prevent="confirmSecond">
      <el-form-item label="二级子客户简称" prop="name">
        <el-autocomplete v-model="draft.name" value-key="client_short_name" :fetch-suggestions="suggestSecond"
          clearable maxlength="100" placeholder="选择已有或输入新简称" style="width:100%"
          @input="draft.id=''" @select="row=>{draft.id=row.id;draft.name=row.client_short_name}" >
          <template #default="{item}">{{ item.client_short_name }} · {{ item.sub_client_code }}</template>
        </el-autocomplete>
      </el-form-item>
    </AppForm>
    <template #footer>
      <el-button @click="secondOpen=false">取消</el-button>
      <el-button type="primary" @click="confirmSecond">确定</el-button>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed, inject, reactive, ref, watch} from 'vue'
import {ElMessage, ElTableColumn as PickerNameColumn, formContextKey} from 'element-plus'
import {createSubClient, getClient} from '@/api/clients'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {matchesSearchFields} from '@/utils/searchMatching'
import ClientShortNameInput from './ClientShortNameInput.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import AppForm from './AppForm.vue'

const props=defineProps({project:{type:Object,required:true},active:{type:Boolean,default:true}})
const emit=defineEmits(['change'])
const parentForm=inject(formContextKey, null)
const isDefen=computed(()=>props.project.subClientShortName?.trim()==='德氛')
const children=ref([]), pickerOpen=ref(false), secondOpen=ref(false)
const pickerClosing=ref(false)
const loading=ref(false), loadError=ref(''), retry=ref(0)
const firstLevel=computed(()=>children.value.filter(row=>!row.parent_sub_client_id))
const canCreate=computed(()=>props.active && props.project.clientId && !parentForm?.disabled && hasPermission('clients:write'))
const createForm=ref(null), creating=ref(false)
const newChild=reactive({shortName:'',fullName:''})
const createRules={shortName:[{required:true,pattern:/\S/,message:'请输入子客户简称',trigger:'blur'}]}
watch(pickerOpen,open=>{
  if(open)Object.assign(newChild,{shortName:'',fullName:''})
})
async function createAndSelect(){
  if(creating.value || !canCreate.value || !createForm.value)return
  const clientId=props.project.clientId
  const version=subClientRequestId
  const current=()=>pickerOpen.value && version===subClientRequestId && props.project.clientId===clientId
  creating.value=true
  try{
    if(!await createForm.value.validate().catch(()=>false) || !current())return
    const shortName=newChild.shortName.trim()
    const fullName=newChild.fullName.trim()
    if(firstLevel.value.some(row=>row.client_short_name?.trim().toLowerCase()===shortName.toLowerCase())){
      ElMessage.warning('该母客户下已有相同简称，请在列表中选择')
      return
    }
    const row=await createSubClient(clientId,{
      parent_client_id:clientId,client_short_name:shortName,client_name:fullName || shortName
    })
    if(!current())return
    children.value.push(row)
    creating.value=false
    select(row)
    ElMessage.success('子客户已添加到客户管理并选中')
  }catch(error){
    if(current())ElMessage.error(getLocalizedErrorMessage(error,'新增子客户失败'))
  }finally{
    creating.value=false
  }
}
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
  if(creating.value)return
  pickerClosing.value=pickerOpen.value
  pickerOpen.value=false
  emit('change',{...firstFields(row),...(props.project.subClientId!==row.id?emptySecond:{})})
}
function openSecond(){
  draft.id=props.project.secondSubClientId || ''
  draft.name=props.project.secondSubClientShortName || ''
  secondOpen.value=true
}
function promptForSecond(){
  if(!props.active || !canEditSecond.value || parentForm?.disabled || !isDefen.value || secondOpen.value
    || props.project.secondSubClientId || props.project.secondSubClientShortName?.trim())return
  openSecond()
}
function promptTypedSecond(){
  if(!props.project.subClientId)promptForSecond()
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
      pickerClosing.value=false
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
// 等一级档案和已保存的二级信息回显完毕。取消弹窗或清除二级标签时不反复提示。
watch(()=>props.active && !loading.value && !pickerClosing.value && isDefen.value && props.project.subClientId,
  id=>{if(id)promptForSecond()}, {immediate:true,flush:'post'})
</script>
<style scoped>
.sub-client-full{display:flex;gap:10px;width:100%;min-width:0}
.sub-client-full .el-input{flex:1;min-width:0}
.project-sub-client-hint{display:flex;align-items:center;flex-wrap:wrap;gap:8px;color:var(--el-text-color-secondary);font-size:13px;margin:-4px 0 12px;line-height:1.5}
.picker-context{margin:0 0 12px;overflow-wrap:anywhere}
.picker-footer{width:100%;min-width:0;text-align:left}
.picker-actions{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;row-gap:6px}
.picker-actions span{margin-right:auto;font-size:13px;color:var(--el-text-color-secondary)}
:global(.project-child-picker .el-dialog__footer:has(.picker-footer)){max-height:55vh;overflow-y:auto}
.second-client-prompt{margin:0 0 14px;color:var(--el-color-primary);font-weight:600}
:global(.project-child-picker){max-height:88vh;display:flex;flex-direction:column;overflow:hidden}
:global(.el-dialog.draggable-form-dialog.project-child-picker:not(.is-fullscreen)){max-width:calc(100vw - 32px)!important}
:global(.project-child-picker .el-dialog__body){min-height:0;overflow:auto}
:global(.project-child-picker .el-dialog__header),:global(.project-child-picker .el-dialog__footer){flex:none}
:global(.project-child-picker .el-table__row){cursor:pointer}
@media(max-width:760px){.sub-client-full{flex-wrap:wrap}.sub-client-full .el-input{flex-basis:100%}}
</style>
