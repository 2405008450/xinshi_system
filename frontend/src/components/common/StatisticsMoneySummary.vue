<template>
 <details @toggle="opened=$event.target.open">
  <summary>汇总（折合人民币）</summary>
  <template v-if="opened">
   <p v-if="error" role="alert">{{error}} <el-button link @click="load">重新加载汇率</el-button></p>
   <template v-else-if="settings"><p v-for="row in converted" :key="row.label">{{row.label}}：{{row.missing.length?`缺少 ${row.missing.join('、')} 汇率，暂无法汇总`:`CNY ${row.amount}`}}</p>
    <StatisticsExchangeRates :settings="settings" :currencies="currencies"/>
   </template><p v-else>正在加载汇率…</p>
  </template>
 </details>
</template>
<script setup>
import {computed,ref,watch,onBeforeUnmount,onMounted} from 'vue'
import api from '@/api'
import {statisticsCnySummary} from '@/utils/statisticsCurrencyConversion'
import StatisticsExchangeRates from './StatisticsExchangeRates.vue'
const props=defineProps({clientId:[String,Number],module:[String,Array],rows:{type:Array,default:()=>[]}})
const opened=ref(false),settings=ref(null),error=ref('')
let controller
const currencies=computed(()=>[...new Set(props.rows.flatMap(row=>Object.keys(row.amounts||{})))])
const converted=computed(()=>props.rows.map(row=>({label:row.label,...statisticsCnySummary(row,settings.value?.rates,props.module,props.clientId)})))
async function load(){controller?.abort();const request=new AbortController();controller=request;error.value='';try{const result=await api.get('/currency-rates',{signal:request.signal});if(!request.signal.aborted)settings.value=result}catch(e){if(!request.signal.aborted)error.value='汇率加载失败，请重试'}}
watch(opened,value=>{if(value)void load();else controller?.abort()})
function refresh(){settings.value=null;if(opened.value)void load()}
onMounted(()=>window.addEventListener('currency-rates-changed',refresh))
onBeforeUnmount(()=>{controller?.abort();window.removeEventListener('currency-rates-changed',refresh)})
</script>
