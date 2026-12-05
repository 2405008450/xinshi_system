<template>
 <div class="translation-chat-heading">
  <div class="translation-chat-heading__title"><ChatProjectFields :project-id="projectId" project-type="translation" :order-no="data.order_no||orderNo" :active="active"/><strong :title="data.project_name||''">{{data.project_name|| (loading?'加载中…':'—')}}</strong></div>
  <div class="translation-chat-heading__meta">
   <span class="translation-chat-heading__direction" :title="directions[0]||''">{{directions[0]||'—'}}</span>
   <el-popover v-if="directions.length>1" title="全部翻译方向" trigger="click" placement="bottom-start" :width="320" :z-index="popoverZ" popper-class="translation-chat-directions">
    <template #reference><el-button link :aria-label="`查看全部${directions.length}个翻译方向`" @mousedown.stop @click="popoverZ=chatOverlayZIndex($event.currentTarget)">+{{directions.length-1}} ▾</el-button></template>
    <ul><li v-for="direction in directions" :key="direction">{{direction}}</li></ul>
   </el-popover>
   <time :title="'客户交稿时间：'+deadline">{{deadline}}</time>
   <el-button v-if="error" link type="danger" @click="load">加载失败，重试</el-button>
  </div>
 </div>
</template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import ChatProjectFields from './ChatProjectFields.vue'
import {loadChatProjectContext} from '@/utils/chatProjectContext'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
const props=defineProps({projectId:String,orderNo:String,active:{type:Boolean,default:true}})
const data=ref({}),loading=ref(false),error=ref(false),popoverZ=ref(100020)
const directions=computed(()=>[...new Set(String(data.value.language_pair||'').split(/[；;\n]+/).map(value=>value.trim()).filter(Boolean))])
const deadline=computed(()=>data.value.deadline?formatBusinessDateTimeMinute(data.value.deadline):'—')
let version=0,timer,activation
async function load(){
 if(!props.active||!props.projectId)return
 const current=++version;loading.value=true;error.value=false
 try{const path=`/chat/conversations/translation/${props.projectId}/deadline-context`;const result=await loadChatProjectContext(path,()=>api.get(path));if(current===version)data.value=result}
 catch{if(current===version)error.value=true}
 finally{if(current===version)loading.value=false}
}
watch(()=>[props.projectId,props.active],()=>{clearTimeout(activation);clearInterval(timer);version++;data.value={};error.value=false;if(props.active){loading.value=true;activation=setTimeout(load,250);timer=setInterval(load,60000)}},{immediate:true})
onBeforeUnmount(()=>{version++;clearTimeout(activation);clearInterval(timer)})
</script>
<style scoped>
.translation-chat-heading{min-width:0;display:flex;flex-direction:column;gap:6px;user-select:text;cursor:text}.translation-chat-heading__title{display:flex;align-items:baseline;gap:8px;min-width:0;flex-wrap:nowrap;font-size:14px;font-weight:700;line-height:24px}.translation-chat-heading__title strong{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:inherit}.translation-chat-heading__title :deep(.chat-project-fields-entry){font:inherit!important;line-height:24px;height:auto;min-height:24px;color:inherit;padding:0}.translation-chat-heading__meta{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap;font-size:12px;line-height:22px;color:#475569}.translation-chat-heading__direction{min-width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.translation-chat-heading__meta time{white-space:nowrap}.translation-chat-heading__meta .el-button{padding:0;margin:0;height:auto;min-height:22px;font-size:12px}
</style>
<style>.translation-chat-directions{max-width:calc(100vw - 32px);box-sizing:border-box}.translation-chat-directions ul{max-height:320px;overflow:auto;margin:0;padding-left:20px;line-height:1.8;overflow-wrap:anywhere}</style>
