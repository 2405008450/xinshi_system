<template>
  <section class="follow-up-actions-page">
    <div class="follow-up-list-actions"><el-button v-if="canWrite" type="primary" :disabled="loading || !!error || !!deleting" @click="beginCreate">新增客户跟进行动</el-button><TableColumnSettings settings-key="client-follow-up-actions" v-model="selectedColumns" :columns="columns" :column-count="2" @reset="resetColumns" /><el-button @click="deletedVisible=true">删除记录</el-button></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-table v-loading="loading" :data="actions" border empty-text="暂无客户跟进行动">
      <el-table-column v-for="column in shownColumns" :key="column.key" :prop="column.key" :label="column.label" :min-width="column.width" show-overflow-tooltip><template #default="{row}">
        <FollowUpActionDetails v-if="column.key==='action_date'" :action-id="row.id">客户跟进行动 · {{dateText(row.action_date)}}</FollowUpActionDetails>
        <template v-else-if="column.key==='created_at'">{{formatBusinessDateTime(row.created_at)}}</template>
        <template v-else>{{row[column.key]===0?0:row[column.key]||'-'}}</template>
      </template></el-table-column>
      <el-table-column label="操作" width="130" fixed="right" align="center"><template #default="{row}">
        <ProjectListRowActions :editable="false" :show-start-request="false" :more-disabled="!!deleting" :extra-actions="[{command:'edit',label:'添加客户与编辑'},{command:'report',label:'填写跟进情况'},...(canWrite?[{command:'delete',label:'删除行动'}]:[])]" @edit="open(row.id)" @extra-command="value=>handleCommand(value,row)" />
      </template></el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
      :page-sizes="[10,20,50]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="page=1;load()" />
    <ClientFollowUpDeletedActions v-if="deletedVisible" v-model="deletedVisible" />
    <ClientFollowUpReport v-if="reportId" :action-id="reportId" :staff="staff" :can-write="canWrite" @close="reportId='';load()" @open-client="openClient" />
    <ClientEditor v-if="clientEditorId" :key="clientEditorId" :editor-client-id="clientEditorId" @editor-closed="clientEditorId=''" @editor-load-error="clientEditorId=''" />
    <DraggableFormDialog v-model="newVisible" title="新增客户跟进行动" append-to-body
      width="min(620px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" class="follow-up-action-dialog">
      <AppForm ref="newForm" :model="newDraft" :rules="newRules" label-position="top" :disabled="creating">
        <el-form-item label="行动日期" prop="action_date"><el-date-picker v-model="newDraft.action_date" type="date"
          value-format="YYYY-MM-DD" format="YYYY年MM月DD日" style="width:100%" /></el-form-item>
        <el-form-item label="行动名称" prop="action_name"><el-input v-model="newDraft.action_name" maxlength="255" placeholder="行动名称（选填）" /></el-form-item>
        <el-form-item label="行动说明" prop="action_description"><el-input v-model="newDraft.action_description" type="textarea" :rows="3" maxlength="10000" placeholder="请输入行动说明" /></el-form-item>
        <el-form-item label="行动主负责人" prop="responsible_id">
          <el-select v-model="newDraft.responsible_id" filterable placeholder="请选择行动主负责人" style="width:100%">
            <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="staffLabel(person)" />
          </el-select>
        </el-form-item>
      </AppForm>
      <ClientFollowUpBoard v-if="newVisible" draft :plan="newPlan" :rows="[]" :staff="staff" :can-write="!creating"
        @saved="value=>newPlan=value" />
      <template #footer><el-button :disabled="creating" @click="newVisible=false">取消</el-button><el-button type="primary" :loading="creating" @click="create">创建行动</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-model="visible" :title="'客户跟进行动 · '+dateText(action.action_date)" append-to-body
      width="min(1500px, calc(100vw - 32px))" top="5vh" class="follow-up-action-dialog" :close-on-click-modal="false"
      :before-close="beforeClose" @closed="load">
      <div v-loading="detailLoading || savingAll">
        <AppForm ref="metaForm" :model="metaDraft" :rules="metaRules" label-position="top" :disabled="savingAll">
          <el-form-item label="行动名称" prop="action_name"><el-input v-model="metaDraft.action_name" maxlength="255" :readonly="!canWrite" /></el-form-item>
          <el-form-item label="行动说明" prop="action_description"><el-input v-model="metaDraft.action_description" type="textarea" :rows="2" maxlength="10000" :readonly="!canWrite" /></el-form-item>
        </AppForm>
        <div class="action-client-picker">
          <label>行动主负责人</label>
          <el-select v-model="actionOwner" filterable :disabled="!canWrite || ownerSaving || detailLoading || savingAll" placeholder="请选择行动主负责人">
            <el-option v-for="person in staff" :key="person.id" :value="person.id" :label="staffLabel(person)" />
          </el-select>
          <el-button v-if="canWrite" :loading="ownerSaving" :disabled="savingAll || !actionOwner || actionOwner===action.responsible_id" @click="saveOwner()">保存负责人</el-button>
          <el-button link @click="showHistory()">行动修改记录</el-button>
          <el-button class="structure-entry" :disabled="detailLoading" @click="structureVisible=true">查看负责人结构</el-button>
        </div>
        <div v-if="canWrite" class="action-client-picker">
          <label>加入客户</label>
          <el-select v-model="selectedClient" filterable remote clearable :remote-method="searchClients"
            :loading="clientLoading || adding" :disabled="savingAll || adding || detailLoading || planBusy || matchingBusy" placeholder="搜索客户编号、全称或简称，逐个加入"
            @visible-change="value=>value&&searchClients('')" @change="addClient">
            <el-option v-for="row in clients" :key="row.id" :value="row.id"
              :label="[row.client_short_name||row.client_name,row.client_code].filter(Boolean).join(' · ')" />
          </el-select>
        </div>
        <ClientFollowUpStructure v-if="structureVisible" :owner-name="staff.find(person=>person.id===actionOwner)?.name||action.responsible_name" :plan="action.plan" :rows="rows" @close="structureVisible=false" />
        <ClientFollowUpMatcher v-if="visible && action.id" ref="matcher" :key="'match-'+action.id" :action-id="action.id" :can-write="canWrite" :disabled="savingAll || planBusy || adding || detailLoading"
          @added="loadAction(true)" @busy="value=>matchingBusy=value" />
        <ClientFollowUpBoard v-if="visible && action.id" ref="assignmentBoard" :key="'board-'+action.id" :action-id="action.id" :plan="action.plan" @assign-start="beginAssign"
          :rows="rows" :staff="staff" :show-details="false" :can-write="canWrite" :disabled="savingAll || adding || matchingBusy || detailLoading" @saved="planSaved" @cleared="clientsCleared" @busy="value=>planBusy=value" @open-client="openClient" />
        <el-alert v-if="detailError" :title="detailError" type="error" :closable="false" />
      </div>
      <template #footer>
        <el-button v-if="canWrite" type="primary" :loading="savingAll" :disabled="!!saving || adding || ownerSaving || planBusy || matchingBusy || detailLoading || !!detailError" @click="saveAll">保存</el-button>
        <el-button v-else @click="close">关闭</el-button>
      </template>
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
import {ref,computed,watch,onMounted,onBeforeUnmount,defineAsyncComponent,nextTick} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import {getClientOptions} from '@/api/clients'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import AppForm from './AppForm.vue'
import ClientFollowUpMatcher from './ClientFollowUpMatcher.vue'
import ClientFollowUpBoard from './ClientFollowUpBoard.vue'
import ClientFollowUpDeletedActions from './ClientFollowUpDeletedActions.vue'
import {followUpHistoryText as historyText} from '@/utils/clientFollowUpHistory'
import TableColumnSettings from './TableColumnSettings.vue'
import {useTableColumns} from '@/composables/useTableColumns'
import ClientFollowUpReport from './ClientFollowUpReport.vue'
import ClientFollowUpStructure from './ClientFollowUpStructure.vue'
import ProjectListRowActions from './ProjectListRowActions.vue'
import FollowUpActionDetails from './FollowUpActionDetails.vue'
import {notifyClientFollowUpChanged} from '@/utils/clientFollowUpSync'
import {clientManagementTarget} from '@/utils/clientManagementWindow'
const ClientEditor=defineAsyncComponent(()=>import('@/views/client/Clients.vue'))
const props=defineProps({canWrite:Boolean})
const emit=defineEmits(['open-client'])
const columns=[{key:'action_date',label:'客户跟进行动',width:230},{key:'action_name',label:'行动名称',width:160},{key:'action_description',label:'行动说明',width:240},{key:'client_count',label:'客户数',width:90},{key:'responsible_name',label:'行动主负责人',width:140},{key:'first_level_names',label:'一级负责人',width:160},{key:'second_level_names',label:'二级负责人',width:160},{key:'created_by_name',label:'登记人',width:130},{key:'created_at',label:'登记时间',width:180}]
const {selectedKeys:selectedColumns,reset:resetColumns}=useTableColumns('client-follow-up-actions',columns,columns.slice(0,7).map(column=>column.key),{legacyDefaultKeys:[['action_date','client_count','responsible_name','first_level_names','second_level_names']]})
const shownColumns=computed(()=>columns.filter(column=>selectedColumns.value.includes(column.key)))
const reportId=ref('')
const clientEditorId=ref(''),structureVisible=ref(false),metaForm=ref(),metaDraft=ref({action_name:'',action_description:''})
const metaRules={action_description:[{required:true,whitespace:true,message:'请填写行动说明',trigger:'blur'}]}
function openClient(id){if(!id)return;if(props.canWrite)clientEditorId.value=id;else clientManagementTarget.value={client_id:id}}
function planSaved(value){action.value.plan=value;notifyClientFollowUpChanged({actionId:action.value.id})}
function clientsCleared(data){action.value.plan=data.plan;rows.value=data.items;matcher.value?.invalidate();notifyClientFollowUpChanged({actionId:action.value.id});ElMessage.success(`已清空${data.removed_count}个行动客户，修改记录已保留`)}
function handleCommand(command,row){if(command==='edit')void open(row.id);else if(command==='report')reportId.value=row.id;else if(command==='delete')void removeAction(row)}
const path='/clients/follow-up-actions'
const actions=ref([]),page=ref(1),pageSize=ref(10),total=ref(0),loading=ref(false),error=ref(''),creating=ref(false)
const visible=ref(false),action=ref({}),rows=ref([]),detailLoading=ref(false),detailError=ref(''),saving=ref('')
const clients=ref([]),selectedClient=ref(''),clientLoading=ref(false),adding=ref(false)
const historyVisible=ref(false),historyRows=ref([]),historyError=ref(''),historyLoading=ref(false)
const staff=ref([]),defaults=ref({}),newVisible=ref(false),newForm=ref(),newDraft=ref({})
const actionOwner=ref(''),ownerSaving=ref(false)
const matcher=ref(),assignmentBoard=ref()
async function beginAssign(){
  const board=assignmentBoard.value?.$el,body=board?.closest('.el-dialog__body')
  const top=board?.getBoundingClientRect().top
  matcher.value?.collapse()
  await nextTick()
  if(board&&body)body.scrollTop+=board.getBoundingClientRect().top-top
}
const savingAll=ref(false)
const deleting=ref(''),deletedVisible=ref(false)
const newPlan=ref({nodes:[],assignments:{},revision:0})
const planBusy=ref(false),matchingBusy=ref(false)
const newRules={...metaRules,action_date:[{required:true,message:'请选择行动日期',trigger:'change'}],responsible_id:[{required:true,message:'请选择行动主负责人',trigger:'change'}]}
let listRequest,detailRequest,clientRequest,historyRequest,timer,newActionId
const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
const dirty=()=>actionOwner.value!==action.value.responsible_id||metaDraft.value.action_name!==(action.value.action_name||'')||metaDraft.value.action_description!==(action.value.action_description||'')
const staffLabel=person=>[person.name,person.department,person.is_active===false?'停用':null].filter(Boolean).join(' · ')
async function load(){
  listRequest?.abort();const request=listRequest=new AbortController();loading.value=true;error.value=''
  try{const data=await api.get(path,{signal:request.signal,params:{page:page.value,page_size:pageSize.value}})
    if(!request.signal.aborted && !data.items.length && page.value>1){page.value=Math.max(1,Math.ceil(data.total/pageSize.value));return load()}
    if(!request.signal.aborted){actions.value=data.items;total.value=data.total;staff.value=data.staff_options||[];defaults.value=data.defaults||{}}
  }catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取客户跟进行动失败')}
  finally{if(!request.signal.aborted)loading.value=false}
}
async function removeAction(row){
  if(!props.canWrite||deleting.value)return
  deleting.value=row.id
  try{
    try{await ElMessageBox.confirm(`确认删除「客户跟进行动 · ${dateText(row.action_date)}」（主负责人：${row.responsible_name||'-'}，${row.client_count}个客户）？删除后将从行动列表及客户档案跟进列表移除，原内容与修改历史保留在删除记录中。`,'删除客户跟进行动',{type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'})}catch{return}
    await api.delete(path+'/'+row.id);notifyClientFollowUpChanged({actionId:row.id});ElMessage.success('客户跟进行动已删除，删除记录已保留');await load()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'删除客户跟进行动失败'))}
  finally{deleting.value=''}
}
async function create(){
  if(creating.value)return
  if(!await newForm.value?.validate().catch(()=>false))return
  creating.value=true;newActionId ||= createUuid()
  try{const data=await api.post(path,{id:newActionId,...newDraft.value,leaders:newPlan.value.nodes.map(({id,user_id,parent_id})=>({id,user_id,parent_id}))})
    newActionId=null;newVisible.value=false;await open(data.id);page.value=1;void load()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'新增客户跟进行动失败'))}
  finally{creating.value=false}
}
function beginCreate(){newDraft.value={action_name:'',action_description:'',action_date:businessDateTimeInputValue().slice(0,10),responsible_id:defaults.value.responsible_id};const person=staff.value.find(row=>row.id===defaults.value.responsible_id);newPlan.value={nodes:person?[{id:createUuid(),user_id:person.id,name:person.name,parent_id:null}]:[],assignments:{},revision:0};newActionId=null;newVisible.value=true}
watch(()=>newDraft.value.responsible_id,(value,previous)=>{
  if(!newVisible.value)return
  const person=staff.value.find(row=>row.id===value);if(!person)return
  const existing=newPlan.value.nodes.find(row=>!row.parent_id&&row.user_id===value)
  if(existing){newPlan.value.nodes=[existing,...newPlan.value.nodes.filter(row=>row.id!==existing.id)];return}
  const node=newPlan.value.nodes.find(row=>!row.parent_id&&row.user_id===previous)
  if(node){node.user_id=value;node.name=person.name}else newPlan.value.nodes.unshift({id:createUuid(),user_id:value,name:person.name,parent_id:null})
})
async function loadAction(preserve=false){
  detailRequest?.abort();const request=detailRequest=new AbortController();detailLoading.value=true;detailError.value=''
  try{
    const data=await api.get(path+'/'+action.value.id,{signal:request.signal})
    if(request.signal.aborted)return
    action.value=data
    if(!preserve){actionOwner.value=data.responsible_id;metaDraft.value={action_name:data.action_name||'',action_description:data.action_description||''}}
    rows.value=data.items
  }catch(e){if(!request.signal.aborted)detailError.value=getLocalizedErrorMessage(e,'读取行动客户失败')}
  finally{if(!request.signal.aborted)detailLoading.value=false}
}
async function open(id){action.value={id};rows.value=[];selectedClient.value='';visible.value=true;await loadAction()}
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
  try{await api.post(path+'/'+action.value.id+'/clients/'+id);selectedClient.value='';await loadAction(true);notifyClientFollowUpChanged({clientId:id,actionId:action.value.id})}
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,'加入客户失败'))}
  finally{adding.value=false}
}
async function beforeClose(done){
  if(saving.value||adding.value||ownerSaving.value||planBusy.value||matchingBusy.value||savingAll.value)return
  if(dirty()){try{await ElMessageBox.confirm('有未保存的客户跟进内容，确认关闭并放弃这些修改？','关闭行动',{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续填写'})}catch{return}}
  done()
}
async function saveOwner(silent=false,metadata=false){
  if(!actionOwner.value||ownerSaving.value)return false
  ownerSaving.value=true
  try{
    const data=await api.put(path+'/'+action.value.id,{revision:action.value.revision,responsible_id:actionOwner.value,...(metadata?metaDraft.value:{})})
    action.value.revision=data.revision;action.value.responsible_id=actionOwner.value
    if(metadata)Object.assign(action.value,metaDraft.value)
    action.value.responsible_name=staff.value.find(person=>person.id===actionOwner.value)?.name||''
    notifyClientFollowUpChanged({actionId:action.value.id})
    if(!silent)ElMessage.success('行动主负责人已保存，修改记录已保留')
    return true
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'保存负责人失败'));return false}
  finally{ownerSaving.value=false}
}
async function saveAll(){
  if(!props.canWrite||savingAll.value||saving.value||adding.value||ownerSaving.value||planBusy.value||matchingBusy.value||detailLoading.value||detailError.value)return
  if(!actionOwner.value){ElMessage.warning('请选择行动主负责人');return}
  if(!await metaForm.value?.validate().catch(()=>false))return
  savingAll.value=true
  try{
    if(dirty()&&!await saveOwner(true,true))return
    matcher.value?.clear(true)
    ElMessage.success('客户跟进行动已保存');visible.value=false
  }finally{savingAll.value=false}
}
function close(){void beforeClose(()=>{visible.value=false})}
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
.action-client-picker label{white-space:nowrap}.structure-entry{margin-left:auto}
.action-history-content{white-space:pre-wrap;overflow-wrap:anywhere}
.el-pagination{flex-wrap:wrap}
</style>
<style>
.follow-up-action-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.follow-up-action-dialog .el-dialog__header,.follow-up-action-dialog .el-dialog__footer{flex-shrink:0}
.follow-up-action-dialog .el-dialog__body{min-height:0;overflow-y:auto}
</style>
