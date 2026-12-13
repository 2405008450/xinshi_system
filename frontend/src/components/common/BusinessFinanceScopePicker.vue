<template>
 <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="load()">
  <el-form-item>
        <FinanceManagerFilterButton v-model="localManagerQuery" :scope-key="module+'.statement'" @change="resetScope"/>
        <el-button v-if="managerOverride" link @click="managerOverride=null;resetScope()">沿用当前经理范围</el-button>
      </el-form-item>
  <el-form-item label="客户"><el-select v-model="filters.client" filterable remote clearable :remote-method="searchClients" :loading="loading" placeholder="搜索并选择客户" style="width:260px" @change="changeClient"><el-option v-for="row in clients" :key="row.id" :value="row.id" :label="row.label"/></el-select></el-form-item>
  <el-form-item v-if="filters.client" label="项目／结算范围"><el-select :model-value="modelValue" filterable :loading="loading" placeholder="请选择项目" style="width:320px" @update:model-value="choose"><el-option v-for="row in projects" :key="row.id" :value="row.id" :label="row.order_no+' · '+row.project_name"/></el-select></el-form-item>
  <el-alert v-if="error" :title="error" type="error" :closable="false"/>
 </AppForm>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'

import {computed,onMounted,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import AppForm from './AppForm.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({modelValue:String,module:{type:String,default:'interpretation'},query:{type:Object,default:()=>({})}})
const managerOverride=ref(null)
const localManagerQuery=computed({
  get:()=>managerOverride.value||props.query,
  set:value=>{managerOverride.value=value},
})
const scopedParams=()=>managerOverride.value?{...props.query,...managerOverride.value,fixed_manager_name:undefined}:props.query

const emit=defineEmits(['update:modelValue','select'])
const filters=reactive({client:''})
useFilterSession("components/common/BusinessFinanceScopePicker.vue", { filters })

const rows=ref([]),clientRows=ref([]),loading=ref(false),error=ref('');let sequence=0,controller,timer
const clients=computed(()=>[...new Map(clientRows.value.filter(row=>row.client_id).map(row=>[row.client_id,{id:row.client_id,label:row.client_short_name||row.client_name||row.client_full_name||row.client_id}])).values()])
const projects=computed(()=>rows.value.filter(row=>!filters.client||row.client_id===filters.client))
async function load(keyword='',forClients=false){const seq=++sequence;controller?.abort();const request=controller=new AbortController();loading.value=true;error.value='';try{const params={...scopedParams(),client_id:forClients?undefined:filters.client||undefined,keyword,skip:0,limit:100};const data=await api.get(props.module==='interpretation'?'/interpretation-customer-finance/page':`/business-finance/${props.module}/page`,{params,paramsSerializer:{indexes:null},signal:request.signal});if(seq!==sequence)return;rows.value=data.items||[];if(forClients)clientRows.value=rows.value}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'结算项目加载失败')}finally{if(seq===sequence)loading.value=false}}
function searchClients(keyword){clearTimeout(timer);if(!keyword)return void load('',true);timer=setTimeout(()=>void load(keyword,true),400)}
function choose(id){emit('update:modelValue',id);emit('select',projects.value.find(row=>row.id===id)||null)}
async function changeClient(){choose('');if(!filters.client)return;await load();if(projects.value.length)choose(projects.value[0].id)}
watch(()=>JSON.stringify(props.query),()=>{managerOverride.value=null;resetScope()})
function resetScope(){clearTimeout(timer);filters.client='';rows.value=[];choose('');void load('',true)}
onMounted(()=>void load('',true));onBeforeUnmount(()=>{sequence++;controller?.abort();clearTimeout(timer)})
</script>
