<template>
  <section class="client-group" :class="{'drop-active':dragOver}" @dragover="over" @dragleave="leave" @drop.prevent="drop">
    <header><strong>{{groupLabel}} · {{total}}</strong><div v-if="canExpand"><el-button link @click="expanded=items.map(client=>client.id)">全部展开</el-button><el-button link @click="expanded=[]">全部收起</el-button></div></header>
    <el-input v-model="keyword" :aria-label="`${groupLabel}搜索`" placeholder="搜索客户或子客户名称、简称或编号" clearable @input="queueSearch" @keyup.enter="search"><template #append><el-button @click="search">查询</el-button></template></el-input><el-button @click="resetRememberedFilters(['pageSize','page','keyword']); search('')">重置</el-button>
    <el-alert v-if="error" :title="error" type="error" :closable="false">
      <el-button link type="primary" :disabled="loading" @click="load">重试</el-button>
    </el-alert>
    <div v-loading="loading" class="client-group-list">
      <p v-if="settlementScope!=='special'" class="drop-hint">{{dragOver?'松开鼠标移入此栏':'可将另一栏的客户拖到这里'}}</p>
      <el-empty v-if="!items.length&&!loading&&!error" description="当前月份没有匹配客户" :image-size="55" />
      <el-collapse v-model="expanded">
        <el-collapse-item v-for="client in items" :key="client.id" :name="client.id" :disabled="!canExpand">
          <template #title><div class="client-title" :draggable="canWrite&&!moving&&settlementScope!=='special'" @dragstart="startDrag($event,client)" @dragend="dragOver=false"><div class="client-name-line"><strong>{{client.shortName||client.name}}</strong><el-select v-if="canExpand" :model-value="client.progress||'not_started'" :disabled="!canWrite||progressSaving.has(client.id)" size="small" :aria-label="settlementScope==='special'?'特殊结算进度':'对账单进度'" style="width:115px" @click.stop @mousedown.stop @dragstart.prevent.stop @change="saveProgress(client,$event)"><el-option label="未开始" value="not_started" /><el-option label="部分完成" value="partial" /><el-option label="全部完成" value="completed" /></el-select>
                  <el-button v-if="canExpand" size="small" @mousedown.stop @keydown.stop @dragstart.prevent.stop @click.stop="emit('invoice',{clientId:client.id,name:client.shortName||client.name,months:[month],periodNumber})">发票</el-button></div><small>{{client.code}} · {{client.projectCount}} 个项目<span v-if="client.pendingCount"> · 待入账 {{client.pendingCount}} 项</span> · 客户经理：{{client.clientManagers?.join('、')||'未分配'}}</small></div></template>
          <CustomerStatementSubClientWorkspaces v-if="required&&settlementScope!=='special'" :client="client" :month="month" :period-number="periodNumber" :manager-query="managerQuery" />
          <CustomerStatementClientWorkspace :client="client" :month="month"
            :period-number="periodNumber" :settlement-scope="settlementScope" :required="required" :moving="moving"
            :manager-query="managerQuery" @move-client="emit('move-client',$event)" />
        </el-collapse-item>
      </el-collapse>
    </div>
    <el-pagination v-if="total>0" v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" @size-change="page=1;load()" :total="total" layout="sizes, slot,prev,pager,next" @current-change="load"><span class="statement-pagination-total">共 {{total}} 个客户</span></el-pagination>
  </section>
</template>
<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/common/CustomerStatementClientGroup.vue")

import {computed,onBeforeUnmount,ref,watch} from 'vue'
import CustomerStatementClientWorkspace from './CustomerStatementClientWorkspace.vue'
import CustomerStatementSubClientWorkspaces from './CustomerStatementSubClientWorkspaces.vue'
import {getStatementCustomerGroups,setStatementProgress} from '@/api/translationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {hasPermission} from '@/utils/permission'
const props=defineProps({keywordValue:{type:String,default:''},periodNumber:Number,settlementScope:String,required:Boolean,month:String,progressFilter:String,moving:Boolean,managerQuery:{type:Object,default:()=>({})}})
const emit=defineEmits(['drop-client','move-client','manager-rows','managers','keyword-change','invoice'])
const groupLabel=computed(()=>props.settlementScope==='special'
  ? (props.required?'特殊结算客户':'非特殊结算客户')
  : (props.required?'需对账单客户':'无需对账单客户'))
const canExpand=computed(()=>props.settlementScope!=='special'||props.required)
const canWrite=hasPermission('projects:write'),pageSize=ref(20)
useFilterSession("components/common/CustomerStatementClientGroup.vue", { pageSize })

const progressSaving=ref(new Set())
const items=ref([]),total=ref(0),page=ref(1),keyword=ref(props.keywordValue),expanded=ref([]),loading=ref(false),error=ref(''),dragOver=ref(false)
useFilterSession("components/common/CustomerStatementClientGroup.vue", { page, keyword })

let controller,sequence=0,timer
async function load(){
  if(!props.month)return
  clearTimeout(timer);controller?.abort();controller=new AbortController();const seq=++sequence;loading.value=true;error.value=''
  try{const data=await getStatementCustomerGroups({...props.managerQuery,billing_month:props.month,period_number:props.periodNumber,settlement_scope:props.settlementScope,statement_required:props.required,progress:props.progressFilter||undefined,keyword:keyword.value.trim()||undefined,skip:(page.value-1)*pageSize.value,limit:pageSize.value},{signal:controller.signal});if(seq!==sequence)return;items.value=data.items||[];total.value=data.total||0;expanded.value=expanded.value.filter(id=>items.value.some(client=>client.id===id))}
  catch(e){if(seq===sequence&&e.code!=='ERR_CANCELED'){error.value=getLocalizedErrorMessage(e,'客户加载失败');items.value=[];emit('managers',[])}}
  finally{if(seq===sequence)loading.value=false}
}
async function saveProgress(client,progress){progressSaving.value.add(client.id);try{const result=await setStatementProgress(client.id,{billing_month:props.month,progress,revision:client.progressRevision||0,...props.managerQuery});Object.assign(client,result);if(props.progressFilter&&props.progressFilter!==progress)await load()}catch(e){error.value=getLocalizedErrorMessage(e,'对账单进度保存失败');if(e.response?.status===409)await load()}finally{progressSaving.value.delete(client.id)}}
function search(){page.value=1;void load()}
function queueSearch(value){emit('keyword-change',value);clearTimeout(timer);controller?.abort();sequence++;if(!value.trim())search();else timer=setTimeout(search,400)}
function startDrag(event,client){if(!canWrite||props.moving||props.settlementScope==='special'){event.preventDefault();return}event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/x-statement-client',JSON.stringify({...client,statementRequired:props.required,statementBillingMonth:props.month}))}
function over(event){if(!canWrite||props.moving||props.settlementScope==='special'||!Array.from(event.dataTransfer?.types||[]).includes('application/x-statement-client'))return;event.preventDefault();event.dataTransfer.dropEffect='move';dragOver.value=true}
function drop(event){dragOver.value=false;if(!canWrite||props.moving||props.settlementScope==='special')return;try{const value=JSON.parse(event.dataTransfer.getData('application/x-statement-client'));emit('drop-client',value)}catch{}}
function leave(event){if(!event.currentTarget.contains(event.relatedTarget))dragOver.value=false}
watch([items,expanded],()=>{const shown=expanded.value.length?items.value.filter(client=>expanded.value.includes(client.id)):items.value;emit('manager-rows',shown);emit('managers',[...new Set(shown.flatMap(client=>client.clientManagers||[]))])},{deep:true})
watch(()=>[props.month,props.periodNumber,props.progressFilter,JSON.stringify(props.managerQuery)],()=>{expanded.value=[];search()},{immediate:true})
watch(()=>props.keywordValue,value=>{if(value!==keyword.value){keyword.value=value;queueSearch(value)}})
onBeforeUnmount(()=>{sequence++;clearTimeout(timer);controller?.abort()})
defineExpose({refresh:search})
</script>
<style scoped>
.client-name-line{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.client-group{min-width:0;border:1px solid var(--el-border-color);border-radius:8px;padding:12px;background:#fff}.client-group.drop-active{outline:2px solid var(--el-color-primary)}header{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}.client-group-list{min-height:150px}.drop-hint{font-size:11px;color:var(--el-text-color-secondary);margin:8px 0}.client-title{display:grid;gap:3px;flex:1;min-width:0;line-height:1.5;padding:10px 0}.client-title[draggable=true]{cursor:grab}.client-title small{color:var(--el-text-color-secondary);font-size:11px;overflow-wrap:anywhere}.client-workspace{min-width:0;overflow-x:auto}.client-group :deep(.el-collapse-item__header){height:auto;min-height:52px;gap:8px}.client-group :deep(.el-collapse-item__content){padding-bottom:12px}.el-pagination{margin-top:12px;max-width:100%;overflow-x:auto}
</style>
