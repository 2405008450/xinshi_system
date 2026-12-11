<template>
  <DraggableFormDialog :model-value="true" :title="title" append-to-body width="min(1500px, calc(100vw - 32px))" top="5vh"
    class="follow-up-action-dialog follow-up-report-dialog" :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="value=>!value&&emit('close')">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="title"
      :fetch-suggestions="fetchFieldSuggestions" placeholder="搜索本页客户或说明字段" @select="locateDialogField" @clear="clearFieldSearch"><template #actions><el-checkbox v-model="onlyMine" @change="applyFilters">我的跟进客户</el-checkbox></template></DialogFieldSearchHeader></template>
    <div ref="bodyRef" v-loading="loading">
      <el-descriptions :column="2" border size="small" class="report-summary">
        <el-descriptions-item label="行动名称" :span="2">{{action.action_name||'-'}}</el-descriptions-item>
        <el-descriptions-item label="行动主负责人">{{action.responsible_name||'-'}}</el-descriptions-item>
        <el-descriptions-item label="行动日期">{{dateText(action.action_date)}}</el-descriptions-item>
      </el-descriptions>
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button v-if="!form.items.length" link @click="load">重试</el-button></el-alert>
      <div class="report-toolbar"><span>筛选与排序作用于全部客户，翻页后未保存的填写内容仍保留。</span><el-button @click="resetFilters">重置筛选和排序</el-button></div>
      <AppForm :model="form" :disabled="saving" :saved-sync-enabled="false">
        <el-table ref="tableRef" :data="pageRows" data-main-table-tools="off" border row-key="id" empty-text="暂无符合条件的客户" @sort-change="sortChanged">
          <el-table-column v-for="column in visibleColumns" :key="column.key" :prop="column.key" :label="column.label" :width="column.key!=='content'?column.width:undefined" :min-width="column.width" sortable="custom">
            <template #header>
              <ColumnHeaderFilter :label="column.label" :active="!!applied[column.key]" @clear="clearFilter(column.key)">
                <el-input v-model="filters[column.key]" clearable :placeholder="'筛选'+column.label" @input="queueFilter(column.key)" @keyup.enter="applyFilters" />
                <el-button link type="primary" @click="applyFilters">查询</el-button>
              </ColumnHeaderFilter>
            </template>
            <template #default="{row}">
              <template v-if="column.key==='client'">
                <el-button link type="primary" :disabled="saving" @click="emit('open-client',row.client_id)">{{row.client_short_name||row.client_name}}</el-button>
                <small>{{row.client_code}}</small>
              </template>
              <ScreenshotInput allow-screenshots v-else-if="column.key==='customer_description'||column.key==='content'" v-model="row[column.key]" type="textarea" :rows="3" maxlength="10000"
                :readonly="!canWrite" :disabled="saving" :aria-label="(row.client_short_name||row.client_name)+column.label"
                :data-dialog-field-search-label="(row.client_short_name||row.client_name)+' '+column.label" @update:model-value="column.key==='content'&&noteEdited(row)" />
              <ReadonlyField v-else-if="column.key==='followed_by'&&noteStamped(row)" :model-value="row.followed_by" source="auto" tooltip="以实际保存跟进情况说明的账号为准" :aria-label="(row.client_short_name||row.client_name)+'跟进/填写人'" />
              <el-select v-else-if="column.key==='followed_by'" v-model="row.followed_by" filterable :disabled="saving||!canWrite" placeholder="请选择跟进/填写人" style="width:100%" :aria-label="(row.client_short_name||row.client_name)+'跟进/填写人'">
                <el-option v-if="row.followed_by&&!staff.some(person=>person.name===row.followed_by)" :label="row.followed_by+'（原记录）'" :value="row.followed_by" />
                <el-option v-for="person in staff" :key="person.id" :value="person.name" :label="[person.name,person.department,person.is_active===false?'停用':null].filter(Boolean).join(' · ')" />
              </el-select>
              <ReadonlyField v-else-if="column.key==='followed_on'&&noteStamped(row)" :model-value="row.followed_on" source="auto" tooltip="以实际保存跟进情况说明的日期为准，操作记录保留完整时间" :aria-label="(row.client_short_name||row.client_name)+'跟进时间'" />
              <div v-else-if="column.key==='followed_on'" class="follow-up-date-cell"><el-date-picker v-model="row.followed_on" type="date" :clearable="false" value-format="YYYY-MM-DD" format="YYYY-MM-DD" :disabled="saving||!canWrite" style="width:100%" :aria-label="(row.client_short_name||row.client_name)+'跟进时间'" /></div>
              <template v-else>{{leaderValue(row,column.key)}}</template>
            </template>
          </el-table-column>
        </el-table>
      </AppForm>
    </div>
    <template #footer>
      <div class="report-footer">
        <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="matchedIds.length" :page-sizes="[10,20,50]" layout="total, sizes, prev, pager, next" @current-change="clearFieldSearch" @size-change="page=1;clearFieldSearch()" />
        <el-button v-if="canWrite" type="primary" :loading="saving" :disabled="loading||!loaded" @click="save">保存</el-button>
        <el-button v-else @click="close">关闭</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>
<script setup>
import {ref,reactive,computed,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import AppForm from './AppForm.vue'
import ColumnHeaderFilter from './ColumnHeaderFilter.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import ScreenshotInput from './ScreenshotInput.vue'
import {waitForScreenshotUploads} from '@/utils/screenshotUploads'
import {notifyClientFollowUpChanged,listenClientFollowUpChanges} from '@/utils/clientFollowUpSync'
import {markManagedDraft} from '@/utils/autoDrafts'
import ReadonlyField from './ReadonlyField.vue'
const props=defineProps({actionId:String,canWrite:Boolean,staff:{type:Array,default:()=>[]}})
const emit=defineEmits(['close','open-client'])
const action=ref({}),form=reactive({items:[]}),loading=ref(false),loaded=ref(false),saving=ref(false),error=ref('')
// A generic whole-form draft can replace the server roster and leave pagination IDs stale.
// This editor manages row drafts and revisions itself, including across pages and refreshes.
markManagedDraft(form)
const page=ref(1),pageSize=ref(10),matchedIds=ref([]),tableRef=ref(),bodyRef=ref()
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(bodyRef)
const columns=[{key:'first',label:'一级负责人',width:126},{key:'second',label:'二级负责人',width:84},{key:'client',label:'客户',width:154},{key:'customer_description',label:'客户情况说明',width:270},{key:'content',label:'跟进情况说明',width:270},{key:'followed_by',label:'跟进/填写人',width:133},{key:'followed_on',label:'跟进时间',width:132}]
const filters=reactive(Object.fromEntries(columns.map(column=>[column.key,'']))),applied=reactive({...filters}),onlyMine=ref(false)
const sort=ref({prop:null,order:null}),baseline=new Map(),timers=new Map()
let request
const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
const title=computed(()=>'填写跟进情况 · '+dateText(action.value.action_date)+(action.value.action_name?' · '+action.value.action_name:''))
const nodes=computed(()=>new Map((action.value.plan?.nodes||[]).map(node=>[node.id,node])))
const visibleColumns=computed(()=>columns.filter(column=>column.key!=='second'||(action.value.plan?.nodes||[]).some(node=>node.parent_id)))
const pageRows=computed(()=>{const lookup=new Map(form.items.map(row=>[row.id,row]));return matchedIds.value.slice((page.value-1)*pageSize.value,page.value*pageSize.value).map(id=>lookup.get(id)).filter(Boolean)})
const signature=row=>JSON.stringify([row.customer_description,row.content,row.followed_by,row.followed_on])
const changed=()=>form.items.filter(row=>baseline.get(row.id)!==signature(row))
const original=row=>JSON.parse(baseline.get(row.id)||'[]')
const noteStamped=row=>!!row.content?.trim()||original(row)[1]!==row.content
function noteEdited(row){
  const before=original(row)
  if(row.content!==before[1]){
    row.followed_by=action.value.current_user_name||localStorage.getItem('user_name')||row.followed_by
    row.followed_on=businessDateTimeInputValue().slice(0,10)
  }else{row.followed_by=before[2];row.followed_on=before[3]}
}
function leaderValue(row,key){
  const node=nodes.value.get(action.value.plan?.assignments?.[row.id])
  if(!node)return key==='first'?'待分配':'-'
  return key==='first'?(node.parent_id?nodes.value.get(node.parent_id)?.name||'-':node.name):(node.parent_id?node.name:'-')
}
function values(row,key){return key==='client'?[row.client_short_name,row.client_name,row.client_code]:key==='first'||key==='second'?[leaderValue(row,key)]:[row[key]]}
function applyFilters(){
  for(const timer of timers.values())clearTimeout(timer);timers.clear()
  Object.assign(applied,filters);page.value=1;clearFieldSearch()
  const currentName=action.value.current_user_name||localStorage.getItem('user_name')||''
  const currentId=action.value.current_user_id||localStorage.getItem('user_id')||''
  const selected=form.items.filter(row=>{
    const assigned=nodes.value.get(action.value.plan?.assignments?.[row.id]),parent=assigned?.parent_id?nodes.value.get(assigned.parent_id):null
    const mine=(currentName&&row.followed_by===currentName)||(currentId&&(assigned?.user_id===currentId||parent?.user_id===currentId))
    return (!onlyMine.value||mine)&&visibleColumns.value.every(column=>matchesSearchFields(values(row,column.key),applied[column.key]))
  })
  if(sort.value.prop&&sort.value.order){const direction=sort.value.order==='ascending'?1:-1;selected.sort((a,b)=>direction*values(a,sort.value.prop).join(' ').localeCompare(values(b,sort.value.prop).join(' '),'zh-CN',{numeric:true})||a.id.localeCompare(b.id))}
  matchedIds.value=selected.map(row=>row.id)
}
function queueFilter(key){clearTimeout(timers.get(key));if(!filters[key])applyFilters();else timers.set(key,setTimeout(applyFilters,400))}
function clearFilter(key){filters[key]='';applyFilters()}
function sortChanged(value){sort.value=value;applyFilters()}
function resetFilters(){for(const key of Object.keys(filters))filters[key]='';onlyMine.value=false;sort.value={prop:null,order:null};tableRef.value?.clearSort();applyFilters()}
async function load(preserve=false){
  request?.abort();const current=request=new AbortController();loading.value=true;error.value=''
  try{const data=await api.get('/clients/follow-up-actions/'+props.actionId,{signal:current.signal});if(current.signal.aborted)return
    const drafts=new Map(preserve?changed().map(row=>[row.id,row]):[]),oldPage=page.value
    action.value=data;form.items=data.items.map(row=>drafts.get(row.id)||({...row,followed_on:businessDateTimeInputValue(row.followed_at||row.followed_on+'T00:00:00+08:00').slice(0,10)}));if(!preserve)baseline.clear();for(const row of form.items)if(!drafts.has(row.id))baseline.set(row.id,signature(row));loaded.value=true;applyFilters();if(preserve)page.value=Math.min(oldPage,Math.max(1,Math.ceil(matchedIds.value.length/pageSize.value)))
  }catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'读取客户跟进情况失败')}
  finally{if(!current.signal.aborted)loading.value=false}
}
async function save(){
  if(saving.value||!props.canWrite||!loaded.value)return
  if(changed().some(row=>!row.followed_by?.trim()||!row.followed_on)){ElMessage.warning('请选择跟进/填写人并填写跟进日期');return}
  saving.value=true;error.value=''
  try{if(!await waitForScreenshotUploads(bodyRef.value)){error.value='附件上传失败，请处理后再保存';return}for(const row of changed()){
    const data=await api.put(`/clients/follow-up-actions/${props.actionId}/items/${row.id}`,{
      revision:row.revision,customer_description:row.customer_description,content:row.content,followed_on:row.followed_on,followed_by:row.followed_by.trim(),planned_contact_id:row.planned_contact_id||null,
    });row.revision=data.revision;if(data.followed_by!==undefined)row.followed_by=data.followed_by;if(data.followed_on)row.followed_on=data.followed_on;baseline.set(row.id,signature(row));notifyClientFollowUpChanged({clientId:row.client_id,actionId:props.actionId})
  }ElMessage.success('跟进情况已保存');emit('close')}
  catch(e){error.value=getLocalizedErrorMessage(e,'保存跟进情况失败，未保存的内容已保留')}
  finally{saving.value=false}
}
async function beforeClose(done){
  if(saving.value)return
  if(changed().length){try{await ElMessageBox.confirm('跟进情况有未保存修改，确认放弃？','关闭填写窗口',{type:'warning',confirmButtonText:'放弃修改',cancelButtonText:'继续填写'})}catch{return}}
  done()
}
function close(){void beforeClose(()=>emit('close'))}
onMounted(load)
const stopSync=listenClientFollowUpChanges(detail=>{if(!saving.value&&detail.actionId===props.actionId)void load(true)})
onBeforeUnmount(()=>{stopSync();request?.abort();for(const timer of timers.values())clearTimeout(timer)})
</script>
<style scoped>
.report-summary{margin-bottom:14px}.report-toolbar,.report-footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.report-toolbar{margin:12px 0;color:var(--el-text-color-secondary);font-size:13px}small{display:block;color:var(--el-text-color-secondary)}.report-footer .el-pagination{flex-wrap:wrap;max-width:100%}
</style>
<style scoped>
.follow-up-date-cell :deep(.el-input__prefix){display:none}.follow-up-date-cell :deep(.el-input__wrapper){padding-left:6px;padding-right:6px}
</style>
