<template>
  <section class="follow-up-actions-page">
    <div><el-button v-if="canWrite" type="primary" :disabled="loading || !!error" @click="beginCreate">新增跟进行动</el-button></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-table v-loading="loading" :data="actions" border empty-text="暂无跟进行动">
      <el-table-column label="跟进行动" min-width="210"><template #default="{row}">跟进行动 · {{dateText(row.action_date)}}</template></el-table-column>
      <el-table-column prop="client_count" label="客户数" width="100" />
      <el-table-column prop="responsible_name" label="行动负责人" width="140" />
      <el-table-column prop="created_by_name" label="登记人" width="130" />
      <el-table-column label="登记时间" min-width="180"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column>
      <el-table-column label="操作" width="120" fixed="right"><template #default="{row}"><el-button link type="primary" @click="open(row.id)">查看行动</el-button></template></el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
      :page-sizes="[10,20,50]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="page=1;load()" />
    <DraggableFormDialog v-model="newVisible" title="新增跟进行动" append-to-body
      width="min(620px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" class="follow-up-action-dialog">
      <AppForm ref="newForm" :model="newDraft" :rules="newRules" label-position="top" :disabled="creating">
        <el-form-item label="行动日期" prop="action_date"><el-date-picker v-model="newDraft.action_date" type="date"
          value-format="YYYY-MM-DD" format="YYYY年MM月DD日" style="width:100%" /></el-form-item>
        <el-form-item label="行动负责人" prop="responsible_id">
          <el-select v-model="newDraft.responsible_id" filterable placeholder="请选择行动负责人" style="width:100%">
            <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="staffLabel(person)" />
          </el-select>
        </el-form-item>
      </AppForm>
      <template #footer><el-button :disabled="creating" @click="newVisible=false">取消</el-button><el-button type="primary" :loading="creating" @click="create">创建行动</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-model="visible" :title="'跟进行动 · '+dateText(action.action_date)" append-to-body
      width="min(1500px, calc(100vw - 32px))" top="5vh" class="follow-up-action-dialog" :close-on-click-modal="false"
      :before-close="beforeClose" @closed="load">
      <div v-loading="detailLoading">
        <div class="action-client-picker">
          <label>行动负责人</label>
          <el-select v-model="actionOwner" filterable :disabled="!canWrite || ownerSaving || detailLoading" placeholder="请选择行动负责人">
            <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="staffLabel(person)" />
          </el-select>
          <el-button v-if="canWrite" :loading="ownerSaving" :disabled="!actionOwner || actionOwner===action.responsible_id" @click="saveOwner">保存负责人</el-button>
          <el-button link @click="showHistory()">行动修改记录</el-button>
        </div>
        <div v-if="canWrite" class="action-client-picker">
          <label>加入客户</label>
          <el-select v-model="selectedClient" filterable remote clearable :remote-method="searchClients"
            :loading="clientLoading || adding" :disabled="adding || detailLoading" placeholder="搜索客户编号、全称或简称，逐个加入"
            @visible-change="value=>value&&searchClients('')" @change="addClient">
            <el-option v-for="row in clients" :key="row.id" :value="row.id"
              :label="[row.client_short_name||row.client_name,row.client_code].filter(Boolean).join(' · ')" />
          </el-select>
        </div>
        <el-alert v-if="detailError" :title="detailError" type="error" :closable="false" />
        <el-table :data="rows" border row-key="id" empty-text="请逐个加入本次行动需要跟进的客户">
          <el-table-column label="客户" width="190"><template #default="{row}">
            <strong>{{row.client_short_name||row.client_name}}</strong><div>{{row.client_code}}</div>
          </template></el-table-column>
          <el-table-column label="客户情况说明" min-width="250"><template #default="{row}">
            <el-input v-model="row.customer_description" type="textarea" :rows="3" maxlength="10000"
              :readonly="!canWrite" :disabled="saving===row.id" :aria-label="row.client_short_name+'客户情况说明'" />
          </template></el-table-column>
          <el-table-column label="跟进情况说明" min-width="250"><template #default="{row}">
            <el-input v-model="row.content" type="textarea" :rows="3" maxlength="10000"
              :readonly="!canWrite" :disabled="saving===row.id" :aria-label="row.client_short_name+'跟进情况说明'" />
          </template></el-table-column>
          <el-table-column label="跟进人" width="145"><template #default="{row}">
            <el-input v-model="row.followed_by" maxlength="100" :readonly="!canWrite" :disabled="saving===row.id" :aria-label="row.client_short_name+'跟进人'" />
          </template></el-table-column>
          <el-table-column label="预定联系人" width="190"><template #default="{row}">
            <el-select v-model="row.planned_contact_id" filterable clearable :disabled="!canWrite || saving===row.id"
              placeholder="选择公司人员" :aria-label="row.client_short_name+'预定联系人'">
              <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="staffLabel(person)" />
            </el-select>
          </template></el-table-column>
          <el-table-column label="跟进日期" width="185"><template #default="{row}">
            <el-date-picker v-model="row.followed_on" type="date" value-format="YYYY-MM-DD" format="YYYY年MM月DD日"
              :disabled="!canWrite || saving===row.id" style="width:100%" :aria-label="row.client_short_name+'跟进日期'" />
          </template></el-table-column>
          <el-table-column label="操作" width="115" fixed="right"><template #default="{row}">
            <el-button v-if="canWrite" link type="primary" :loading="saving===row.id" :disabled="!!saving" @click="save(row)">保存</el-button>
            <el-button link @click="showHistory(row)">修改记录</el-button>
          </template></el-table-column>
        </el-table>
      </div>
      <template #footer><el-button :disabled="!!saving || adding || ownerSaving" @click="close">关闭</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-model="historyVisible" title="客户跟进修改记录" append-to-body
      width="min(1000px, calc(100vw - 32px))" top="5vh" class="follow-up-action-dialog">
      <el-alert v-if="historyError" :title="historyError" type="error" :closable="false" />
      <el-table v-loading="historyLoading" :data="historyRows" border>
        <el-table-column label="修改时间" width="180"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column>
        <el-table-column prop="actor_name" label="修改人" width="130" />
        <el-table-column label="变更前" min-width="260"><template #default="{row}"><div class="action-history-content">{{historyText(row.before)}}</div></template></el-table-column>
        <el-table-column label="变更后" min-width="260"><template #default="{row}"><div class="action-history-content">{{historyText(row.after)}}</div></template></el-table-column>
      </el-table>
      <template #footer><el-button @click="historyVisible=false">关闭</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import {createUuid} from '@/utils/uuid'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {getClientOptions} from '@/api/clients'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import AppForm from './AppForm.vue'
defineProps({canWrite:Boolean})
const path='/clients/follow-up-actions'
const actions=ref([]),page=ref(1),pageSize=ref(10),total=ref(0),loading=ref(false),error=ref(''),creating=ref(false)
const visible=ref(false),action=ref({}),rows=ref([]),detailLoading=ref(false),detailError=ref(''),saving=ref('')
const clients=ref([]),selectedClient=ref(''),clientLoading=ref(false),adding=ref(false)
const historyVisible=ref(false),historyRows=ref([]),historyError=ref(''),historyLoading=ref(false)
const staff=ref([]),defaults=ref({}),newVisible=ref(false),newForm=ref(),newDraft=ref({})
const actionOwner=ref(''),ownerSaving=ref(false)
const newRules={action_date:[{required:true,message:'请选择行动日期',trigger:'change'}],responsible_id:[{required:true,message:'请选择行动负责人',trigger:'change'}]}
let listRequest,detailRequest,clientRequest,historyRequest,timer,newActionId
const baseline=new Map()
const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
const signature=row=>JSON.stringify([row.customer_description,row.content,row.followed_by,row.followed_on,row.planned_contact_id||null])
const dirty=()=>actionOwner.value!==action.value.responsible_id||rows.value.some(row=>baseline.get(row.id)!==signature(row))
const staffLabel=person=>[person.name,person.department,person.is_active===false?'停用':null].filter(Boolean).join(' · ')
async function load(){
  listRequest?.abort();const request=listRequest=new AbortController();loading.value=true;error.value=''
  try{const data=await api.get(path,{signal:request.signal,params:{page:page.value,page_size:pageSize.value}})
    if(!request.signal.aborted){actions.value=data.items;total.value=data.total;staff.value=data.staff_options||[];defaults.value=data.defaults||{}}
  }catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取跟进行动失败')}
  finally{if(!request.signal.aborted)loading.value=false}
}
async function create(){
  if(creating.value)return
  if(!await newForm.value?.validate().catch(()=>false))return
  creating.value=true;newActionId ||= createUuid()
  try{const data=await api.post(path,{id:newActionId,...newDraft.value})
    newActionId=null;newVisible.value=false;await open(data.id);page.value=1;void load()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'新增跟进行动失败'))}
  finally{creating.value=false}
}
function beginCreate(){newDraft.value={action_date:businessDateTimeInputValue().slice(0,10),responsible_id:defaults.value.responsible_id};newActionId=null;newVisible.value=true}
async function loadAction(preserve=false){
  detailRequest?.abort();const request=detailRequest=new AbortController();detailLoading.value=true;detailError.value=''
  try{
    const data=await api.get(path+'/'+action.value.id,{signal:request.signal})
    if(request.signal.aborted)return
    const drafts=new Map(preserve?rows.value.map(row=>[row.id,row]):[])
    action.value=data
    if(!preserve)actionOwner.value=data.responsible_id
    rows.value=data.items.map(row=>{if(drafts.has(row.id))return drafts.get(row.id);baseline.set(row.id,signature(row));return row})
  }catch(e){if(!request.signal.aborted)detailError.value=getLocalizedErrorMessage(e,'读取行动客户失败')}
  finally{if(!request.signal.aborted)detailLoading.value=false}
}
async function open(id){action.value={id};rows.value=[];baseline.clear();selectedClient.value='';visible.value=true;await loadAction()}
function searchClients(keyword){
  clearTimeout(timer);clientRequest?.abort()
  const request=clientRequest=new AbortController()
  const run=async()=>{
    clientLoading.value=true
    try{const data=await getClientOptions({keyword,limit:50},{signal:request.signal});if(!request.signal.aborted)clients.value=data}
    catch(e){if(!request.signal.aborted)detailError.value=getLocalizedErrorMessage(e,'客户选项加载失败')}
    finally{if(!request.signal.aborted)clientLoading.value=false}
  }
  if(keyword)timer=setTimeout(run,400);else void run()
}
async function addClient(id){
  if(!id||adding.value)return
  if(rows.value.some(row=>row.client_id===id)){ElMessage.info('此客户已在行动列表中');selectedClient.value='';return}
  adding.value=true
  try{await api.post(path+'/'+action.value.id+'/clients/'+id);selectedClient.value='';await loadAction(true)}
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,'加入客户失败'))}
  finally{adding.value=false}
}
async function save(row){
  if(saving.value)return
  if(!row.followed_by?.trim()||!row.followed_on){ElMessage.warning('请填写跟进人和跟进日期');return}
  saving.value=row.id
  try{
    const data=await api.put(path+'/'+action.value.id+'/items/'+row.id,{
      revision:row.revision,customer_description:row.customer_description,content:row.content,
      followed_by:row.followed_by.trim(),followed_on:row.followed_on,
      planned_contact_id:row.planned_contact_id||null,
    })
    row.revision=data.revision;row.followed_by=row.followed_by.trim();baseline.set(row.id,signature(row))
    ElMessage.success('已保存，修改记录已保留')
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'保存客户跟进失败'))}
  finally{saving.value=''}
}
async function beforeClose(done){
  if(saving.value||adding.value||ownerSaving.value)return
  if(dirty()){try{await ElMessageBox.confirm('有未保存的客户跟进内容，确认关闭并放弃这些修改？','关闭行动',{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续填写'})}catch{return}}
  done()
}
async function saveOwner(){
  if(!actionOwner.value||ownerSaving.value)return
  ownerSaving.value=true
  try{
    const data=await api.put(path+'/'+action.value.id,{revision:action.value.revision,responsible_id:actionOwner.value})
    action.value.revision=data.revision;action.value.responsible_id=actionOwner.value
    action.value.responsible_name=staff.value.find(person=>person.id===actionOwner.value)?.name||''
    ElMessage.success('行动负责人已保存，修改记录已保留')
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'保存负责人失败'))}
  finally{ownerSaving.value=false}
}
function close(){void beforeClose(()=>{visible.value=false})}
const historyText=value=>value?(Object.hasOwn(value,'responsible_name')?[
  '行动日期：'+dateText(value.action_date),'行动负责人：'+value.responsible_name,
]:[
  '客户情况说明：'+(value.customer_description||'空'),'跟进情况说明：'+(value.content||'空'),
  '跟进人：'+value.followed_by,'跟进日期：'+dateText(value.followed_on),
  '预定联系人：'+(value.planned_contact_name||'未设置'),
]).join('\n'):'新增前'
async function showHistory(row){
  historyRequest?.abort();const request=historyRequest=new AbortController()
  historyVisible.value=true;historyLoading.value=true;historyRows.value=[];historyError.value=''
  try{const data=await api.get(path+'/'+action.value.id+(row?'/items/'+row.id:'')+'/history',{signal:request.signal});if(!request.signal.aborted)historyRows.value=data.items}
  catch(e){if(!request.signal.aborted)historyError.value=getLocalizedErrorMessage(e,'读取修改记录失败')}
  finally{if(!request.signal.aborted)historyLoading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>{clearTimeout(timer);for(const request of [listRequest,detailRequest,clientRequest,historyRequest])request?.abort()})
</script>
<style scoped>
.follow-up-actions-page{display:grid;gap:14px;min-height:0;overflow:auto}
.action-client-picker{display:flex;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.action-client-picker .el-select{width:min(600px,100%);min-width:0}
.action-client-picker label{white-space:nowrap}
.action-history-content{white-space:pre-wrap;overflow-wrap:anywhere}
.el-pagination{flex-wrap:wrap}
</style>
<style>
.follow-up-action-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.follow-up-action-dialog .el-dialog__header,.follow-up-action-dialog .el-dialog__footer{flex-shrink:0}
.follow-up-action-dialog .el-dialog__body{min-height:0;overflow-y:auto}
</style>
