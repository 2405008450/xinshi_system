<template>
  <div class="report-client-select">
    <el-autocomplete v-model="query" :fetch-suggestions="search" value-key="name" :debounce="400" :aria-label="label" placeholder="选填：搜索并选定已有客户" clearable @focus="editing=true" @input="typed" @select="selected" @blur="checkIntent" @clear="clear" @keyup.enter="checkIntent"><template #default="{item}"><span>{{item.name}}</span><small v-if="item.kind==='sub_client'">子客户</small></template></el-autocomplete>
    <small v-if="error" role="alert">{{error}}</small>
  </div>
</template>
<script setup>
import {onBeforeUnmount,ref,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import {getReportClientOptions} from '@/api/tasks'
const props=defineProps({modelValue:Object,label:String})
const emit=defineEmits(['change'])
const error=ref(''),query=ref(props.modelValue?.name||''),editing=ref(false)
let controller,sequence=0,timer,prompting=false,changedText=false
function invalidate(){sequence++;controller?.abort();error.value=''}
function typed(){changedText=true;clearTimeout(timer);invalidate();emit('change',null)}
function selected(client){changedText=false;clearTimeout(timer);editing.value=false;query.value=client.name;emit('change',client)}
function clear(){changedText=false;clearTimeout(timer);invalidate();query.value='';emit('change',null)}
function checkIntent(){
 clearTimeout(timer)
 timer=setTimeout(()=>{
  editing.value=false
  if(!changedText)return
  changedText=false
  if(!query.value.trim()||props.modelValue?.id&&query.value===props.modelValue.name)return
  query.value=props.modelValue?.name||''
  if(!prompting){prompting=true;ElMessageBox.alert('请在新咨询或者客户管理咨询填写新客户信息','新增客户提示',{type:'warning',confirmButtonText:'知道了'}).catch(()=>{}).finally(()=>{prompting=false})}
 },180)
}
async function search(value,callback){
 invalidate();const current=sequence,request=new AbortController();controller=request
 try{const result=await getReportClientOptions({keyword:value,limit:50,full_name:true,include_sub_clients:true},{signal:request.signal});if(current===sequence)callback(result)}
 catch(err){if(current===sequence&&!request.signal.aborted){error.value='客户加载失败，请重试';callback([])}}
}
watch(()=>props.modelValue?.name,value=>{if(!editing.value)query.value=value||''})
onBeforeUnmount(()=>{clearTimeout(timer);invalidate()})
</script>
<style scoped>.report-client-select,.report-client-select .el-autocomplete{width:100%}.report-client-select small{display:block;color:#b91c1c}</style>
