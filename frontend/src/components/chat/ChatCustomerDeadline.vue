<template><span v-if="applicable" class="chat-customer-deadline" :title="'客户交稿时间：'+label" @mousedown.stop>客户交稿时间：<b>{{label}}</b></span></template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
const props=defineProps({projectId:String,projectType:String,active:{type:Boolean,default:true}}),applicable=ref(false),deadline=ref(null)
const label=computed(()=>deadline.value?formatBusinessDateTimeMinute(deadline.value):'未填写')
let controller,timer,version=0
async function load(){if(!props.active||!props.projectId||!['translation','discussion'].includes(props.projectType))return;controller?.abort();controller=new AbortController();const current=++version;try{const data=await api.get(`/chat/conversations/${props.projectType}/${props.projectId}/deadline-context`,{signal:controller.signal});if(current===version){applicable.value=data.applicable;deadline.value=data.deadline}}catch(e){if(e.code!=='ERR_CANCELED'&&current===version)applicable.value=false}}
watch(()=>[props.projectId,props.projectType,props.active],()=>{clearInterval(timer);controller?.abort();version++;applicable.value=false;deadline.value=null;void load();if(props.active)timer=setInterval(load,60000)},{immediate:true})
onBeforeUnmount(()=>{clearInterval(timer);controller?.abort();version++})
</script>
<style scoped>.chat-customer-deadline{font-size:12px;line-height:20px;color:#475569;max-width:300px;white-space:normal;overflow-wrap:anywhere;user-select:text;cursor:text}.chat-customer-deadline b{font-weight:600;color:#1e293b}</style>
