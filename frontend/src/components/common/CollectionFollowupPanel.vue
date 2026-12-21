<template>
  <section class="collection-followup-panel">
    <h3 v-if="!$slots.ledger">客户跟进过程</h3>
    <p v-if="!$slots.ledger">当前客户经理范围内的客户均可记录，已付款与未付款客户的跟进历史持续保留。</p>
    <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="load">
      <el-form-item label="客户简称"><el-input v-model="filters.keyword" clearable placeholder="客户简称或编号" @input="queue" @keyup.enter="apply"/></el-form-item>
      <el-form-item label="有无跟进"><el-select v-model="filters.presence" clearable placeholder="全部" style="width:125px"><el-option label="有跟进" value="yes"/><el-option label="无跟进" value="no"/></el-select></el-form-item>
      <el-form-item label="跟进人"><el-select v-model="filters.person" clearable filterable placeholder="全部跟进人" style="width:170px" @change="loadSummary"><el-option v-for="person in allPeople" :key="person.id" :value="person.id" :label="person.name"/></el-select></el-form-item>
      <el-form-item><AdvancedFilterPopover v-model:visible="advancedVisible" :count="Number(filters.min!=null)+Number(filters.max!=null)" @clear="filters.min=null;filters.max=null"><el-form-item label="最少跟进次数"><el-input-number v-model="filters.min" :min="0" :precision="0" :controls="false"/></el-form-item><el-form-item label="最多跟进次数"><el-input-number v-model="filters.max" :min="0" :precision="0" :controls="false"/></el-form-item></AdvancedFilterPopover><el-button @click="load">查询</el-button><el-button @click="reset">重置</el-button></el-form-item>
    </AppForm>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <details v-if="managerCounts.length"><summary>各客户经理／跟进人的跟进次数（当前客户范围）</summary><el-table :data="managerCounts" border size="small"><el-table-column type="index" label="序号" width="65" align="center" fixed="left"/><el-table-column prop="person_name" label="跟进人"/><el-table-column prop="count" label="跟进次数"/><el-table-column label="筛选" width="100"><template #default="{row}"><el-button link @click="filters.person=row.person_id;loadSummary()">查看结果</el-button></template></el-table-column></el-table></details>
    <slot name="ledger" v-bind="{summary,summaryKnown,matchedClients:matched,openHistory,add,loading}">
    <el-table v-loading="loading" :data="matched.slice((page-1)*listPageSize,page*listPageSize)" border row-key="id">
      <el-table-column type="index" label="序号" width="65" align="center" fixed="left" :index="index=>(page-1)*listPageSize+index+1"/>
      <el-table-column prop="short_name" label="客户简称" min-width="140"/>
      <el-table-column label="跟进次数" width="120"><template #default="{row}"><el-button link type="primary" @click="openHistory(row)">{{summaryKnown?(summary[row.id]?.count||0)+' 次':'待核对'}}</el-button></template></el-table-column>
      <el-table-column label="各跟进人次数" min-width="260"><template #default="{row}"><span v-for="person in summary[row.id]?.people||[]" :key="person.person_id||person.person_name" class="followup-person-count">{{person.person_name}} {{person.count}} 次</span><span v-if="summaryKnown&&!summary[row.id]?.count">尚无跟进</span></template></el-table-column>
      <el-table-column label="操作" fixed="right" width="200"><template #default="{row}"><el-button v-if="canWrite" link type="primary" @click="add(row)">新增跟进点</el-button><el-button link @click="openHistory(row)">查看跟进过程</el-button></template></el-table-column>
    </el-table><el-pagination :page-sizes="[10,20,50]" v-model:current-page="page" :total="matched.length" v-model:page-size="listPageSize" @size-change="page=1" layout="sizes, total,prev,pager,next"/>
    </slot>
    <DraggableFormDialog v-model="historyVisible" :title="(financeClientShortName(selected||{})||'客户')+' · 跟进过程'" width="min(900px,calc(100vw - 32px))" top="5vh" append-to-body class="collection-followup-dialog">
      <el-alert v-if="historyError" :title="historyError" type="error" :closable="false"/>
      <el-table v-loading="historyLoading" :data="history.items" border><el-table-column type="index" label="序号" width="65" align="center" fixed="left" :index="index=>(historyPage-1)*historyPageSize+index+1"/><el-table-column prop="person_name" label="跟进人" width="130"/><el-table-column label="跟进时间" width="190"><template #default="{row}">{{formatBusinessDateTime(row.occurred_at)}}</template></el-table-column><el-table-column prop="content" label="跟进情况" min-width="300"><template #default="{row}"><ScreenshotText class="followup-content" :text="row.content" /><small>{{ledgerTypes[row.module]}} · 录入人：{{row.actor_name}} · {{formatBusinessDateTime(row.created_at)}}</small></template></el-table-column></el-table>
      <el-pagination :page-sizes="[10,20,50]" v-model:current-page="historyPage" :total="history.total" v-model:page-size="historyPageSize" @size-change="historyPage=1;loadHistory()" layout="sizes, total,prev,pager,next" @current-change="loadHistory"/>
      <template #footer><el-button @click="historyVisible=false">关闭</el-button><el-button v-if="canWrite" type="primary" @click="add(selected)">新增跟进点</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-model="editVisible" title="新增客户跟进点" width="min(760px,calc(100vw - 32px))" top="5vh" append-to-body class="collection-followup-dialog">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldKeyword" title="新增客户跟进点" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch"/></template>
      <div ref="formBody"><AppForm ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="saving" data-auto-draft="off"><el-form-item v-if="module==='all'" label="项目类型" prop="module"><el-select v-model="form.module"><el-option v-for="key in Object.keys(ledgerTypes).slice(1)" :key="key" :label="ledgerTypes[key]" :value="key"/></el-select></el-form-item><el-form-item label="客户简称"><ReadonlyField :model-value="financeClientShortName(selected||{})" source="auto"/></el-form-item><el-form-item label="跟进人" prop="person_id"><el-select v-model="form.person_id" filterable style="width:100%"><el-option v-for="person in allPeople" :key="person.id" :value="person.id" :label="person.name"/></el-select></el-form-item><el-form-item label="跟进时间" prop="occurred_at"><el-date-picker v-model="form.occurred_at" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" placeholder="选择跟进时间（UTC+8）" style="width:100%"/></el-form-item><el-form-item label="跟进情况" prop="content"><PlainInput v-model="form.content" type="textarea" :rows="6" maxlength="10000" show-word-limit/></el-form-item></AppForm><el-alert v-if="saveError" :title="saveError" type="error" :closable="false"/></div>
      <template #footer><el-button :disabled="saving" @click="editVisible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存跟进点</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import {ledgerTypes} from '@/utils/ledgerTypes'
import { createUuid } from '@/utils/uuid'
import {ref as paginationRef} from 'vue'
const historyPageSize=paginationRef(20)


const listPageSize=paginationRef(20)

import {computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import PlainInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'
import api from '@/api'
import {getFinanceManagerOptions} from '@/api/translationCustomerFinance'
import {hasPermission} from '@/utils/permission'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {financeClientShortName} from '@/utils/financeClientShortName'
import AppForm from './AppForm.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import ReadonlyField from './ReadonlyField.vue'
const emit=defineEmits(['filter-change','reset'])
const advancedVisible=ref(false)
const props=defineProps({module:{type:String,default:'translation'},query:{type:Object,default:()=>({})},ledgerClients:Array})
const canWrite=hasPermission('projects:write')||hasPermission('finance:write'),clients=ref([]),summary=ref({}),people=ref([]),managerCounts=ref([]),loading=ref(false),summaryKnown=ref(false),error=ref(''),page=ref(1),keyword=ref('')
const filters=reactive({keyword:'',presence:'',person:'',min:null,max:null})
const allPeople=computed(()=>{const rows=[...people.value];const own=localStorage.getItem('user_id');if(own&&!rows.some(person=>person.id===own))rows.push({id:own,name:localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'本人'});for(const row of managerCounts.value)if(row.person_id&&!rows.some(person=>person.id===row.person_id))rows.push({id:row.person_id,name:row.person_name});return rows})
const matched=computed(()=>clients.value.filter(row=>{const count=summary.value[row.id]?.count||0;if(!summaryKnown.value&&(filters.presence||filters.min!=null||filters.max!=null))return false;return matchesSearchFields([row.short_name,row.code],keyword.value)&&(!filters.presence||(count>0)===(filters.presence==='yes'))&&(filters.min==null||count>=filters.min)&&(filters.max==null||count<=filters.max)}))
watch(()=>[matched.value.map(row=>row.id).join(','),filters.person],()=>emit('filter-change'))
const selected=ref(null),historyVisible=ref(false),historyLoading=ref(false),historyError=ref(''),history=ref({items:[],total:0}),historyPage=ref(1),editVisible=ref(false),saving=ref(false),saveError=ref(''),formRef=ref(),formBody=ref(),form=reactive({module:'',person_id:'',occurred_at:'',content:'',request_id:''})
const rules={module:[{required:true,message:'请选择跟进项目类型',trigger:'change'}],person_id:[{required:true,message:'请选择跟进人',trigger:'change'}],occurred_at:[{required:true,message:'请选择跟进时间',trigger:'change'}],content:[{required:true,whitespace:true,message:'请填写跟进情况',trigger:'blur'}]}
const {fieldSearchRef,fieldSearchKeyword:fieldKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(formBody)
let controller,summaryController,historyController,sequence=0,timer
function apply(){keyword.value=filters.keyword;page.value=1}
function queue(){clearTimeout(timer);if(!filters.keyword.trim())apply();else timer=setTimeout(apply,400)}
watch(()=>[filters.presence,filters.min,filters.max],()=>page.value=1)
function reset(){emit('reset');Object.assign(filters,{keyword:'',presence:'',person:'',min:null,max:null});apply();void load()}
async function load(){
  if(props.ledgerClients){
    clients.value=props.ledgerClients
    apply()
    return loadSummary()
  }
  return loadStandalone()
}
async function loadStandalone(){controller?.abort();const request=controller=new AbortController(),seq=++sequence;loading.value=true;error.value='';try{const values=[];let skip=0,total=0;do{const data=await api.get('/finance-collection-followups/clients',{params:{...props.query,client_manager:props.query.client_manager||props.query.fixed_manager_name,module:props.module,skip,limit:1000},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});values.push(...data.items);total=data.total;skip+=1000}while(skip<total&&!request.signal.aborted);if(seq!==sequence)return;clients.value=values;await loadSummary();apply()}catch(e){if(seq===sequence&&!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'客户跟进列表加载失败')}finally{if(seq===sequence)loading.value=false}}
async function loadSummary(){summaryController?.abort();const request=summaryController=new AbortController();summaryKnown.value=false;summary.value={};managerCounts.value=[];error.value='';try{const values={},counts=new Map();for(let i=0;i<clients.value.length;i+=100){const data=await api.get('/finance-collection-followups/summary',{params:{module:props.module,client_ids:clients.value.slice(i,i+100).map(row=>row.id),person_id:filters.person||undefined},paramsSerializer:{indexes:null},signal:request.signal});for(const row of data.items)values[row.client_id]=row;for(const person of data.people){const key=person.person_id||person.person_name;const previous=counts.get(key)||{...person,count:0};previous.count+=person.count;counts.set(key,previous)}}if(!request.signal.aborted){summaryKnown.value=true;summary.value=values;managerCounts.value=[...counts.values()];page.value=1}}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'跟进次数加载失败')}}
function openHistory(row){selected.value=row;historyPage.value=1;history.value={items:[],total:0};historyVisible.value=true;void loadHistory()}
async function loadHistory(){historyController?.abort();const request=historyController=new AbortController();historyLoading.value=true;historyError.value='';try{const data=await api.get(`/finance-collection-followups/${selected.value.id}`,{params:{module:props.module,person_id:filters.person||undefined,skip:(historyPage.value-1)*historyPageSize.value,limit:historyPageSize.value},signal:request.signal});if(!request.signal.aborted)history.value=data}catch(e){if(!request.signal.aborted)historyError.value=getLocalizedErrorMessage(e,'跟进过程加载失败')}finally{if(!request.signal.aborted)historyLoading.value=false}}
function add(row){selected.value=row;Object.assign(form,{module:props.module==='all'?'':props.module,person_id:localStorage.getItem('user_id')||'',occurred_at:businessDateTimeInputValue(),content:'',request_id:createUuid()});saveError.value='';clearFieldSearch();editVisible.value=true}
async function save(){if(saving.value||!await formRef.value?.validate().catch(()=>false))return;saving.value=true;saveError.value='';try{await api.post(`/finance-collection-followups/${selected.value.id}`,{...form,occurred_at:form.occurred_at.replace(' ','T')+'+08:00'});editVisible.value=false;await loadSummary();if(historyVisible.value)await loadHistory();ElMessage.success('跟进点已保存，次数已更新')}catch(e){saveError.value=getLocalizedErrorMessage(e,'保存跟进点失败')}finally{saving.value=false}}
getFinanceManagerOptions().then(data=>people.value=data.items||[]).catch(()=>{})
watch(()=>[props.module,JSON.stringify(props.query),props.ledgerClients],()=>{
  if(!props.ledgerClients)return load()
  sequence++;controller?.abort();loading.value=false
  clients.value=props.ledgerClients
  void loadSummary()
},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();summaryController?.abort();historyController?.abort();clearTimeout(timer)})
</script>
<style scoped>.collection-followup-panel{padding:12px 0;margin-bottom:18px;border-bottom:1px solid var(--el-border-color)}.collection-followup-panel h3{font-size:15px}.collection-followup-panel p,small{font-size:12px;color:var(--el-text-color-secondary)}.followup-person-count{display:inline-block;margin-right:14px}.followup-content{white-space:pre-wrap;overflow-wrap:anywhere}.el-pagination{margin-top:12px}:global(.collection-followup-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.collection-followup-dialog>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.collection-followup-dialog>.el-dialog__header),:global(.collection-followup-dialog>.el-dialog__footer){flex:none}:global(.collection-followup-dialog>.el-dialog__footer){border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>
