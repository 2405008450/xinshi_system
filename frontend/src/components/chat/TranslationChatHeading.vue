<template>
 <div class="translation-chat-heading">
  <div v-if="!titleOnly" class="translation-chat-heading__meta">
   <time :title="'客户交稿时间：'+deadline">客户交稿时间：<b>{{deadline}}</b></time>
   <span class="translation-chat-heading__service">项目子类型：{{serviceContent}}</span>
   <ChatTranslationDirections :value="data.language_pair || ''" />
   <el-button v-if="error" link type="danger" @click="load">加载失败，重试</el-button>
  </div>
  <div class="translation-chat-heading__title">
   <ChatProjectFields :project-id="projectId" project-type="translation" :order-no="data.order_no||orderNo" :active="active"/>
   <span aria-hidden="true">·</span>
   <strong :title="headingTitle"><template v-if="conversion"><ChatConvertedClient :conversion="conversion"/>{{ projectTitle ? ' · ' + projectTitle : '' }}</template><template v-else>{{ headingTitle || (loading?'加载中…':'—') }}</template></strong>
  </div>
 </div>
</template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import ChatProjectFields from './ChatProjectFields.vue'
import ChatConvertedClient from './ChatConvertedClient.vue'
import {useChatHeadingContext} from '@/composables/useChatHeadingContext'
import {loadChatProjectContext} from '@/utils/chatProjectContext'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
import ChatTranslationDirections from './ChatTranslationDirections.vue'
import {translationChatTitle} from '@/utils/translationChatIdentity'
import {parseTranslationServiceContent} from '@/utils/translationServiceContent'
const props=defineProps({projectId:String,orderNo:String,discussionId:String,discussionConversion:Object,titleOnly:Boolean,active:{type:Boolean,default:true}})
const data=ref({}),loading=ref(false),error=ref(false)
const context=useChatHeadingContext(props,()=>props.active&&!props.discussionId,'translation')
const conversion=computed(()=>props.discussionId?props.discussionConversion:context.value?.clientConversion)
const projectTitle=computed(()=>translationChatTitle({subClientName:data.value.sub_client_name,subClientShortName:data.value.sub_client_short_name,projectName:data.value.project_name}))
const headingTitle=computed(()=>translationChatTitle({clientShortName:conversion.value?.clientShortName||data.value.client_short_name,clientName:data.value.client_name,projectName:projectTitle.value}))
const deadline=computed(()=>data.value.deadline?formatBusinessDateTimeMinute(data.value.deadline):'—')
const serviceContent=computed(()=>{
 const {selected,customText}=parseTranslationServiceContent(data.value.service_content)
 return selected.map(value=>value==='其他排版'&&customText?`${value}：${customText}`:value).join('、')||(loading.value?'读取中…':'未填写')
})
let version=0,timer,activation
async function load(){
 if(!props.active||!props.projectId)return
 const current=++version;loading.value=true;error.value=false
 try{const path=`/chat/conversations/${props.discussionId?'discussion':'translation'}/${props.discussionId||props.projectId}/deadline-context`;const result=await loadChatProjectContext(path,()=>api.get(path));if(current===version)data.value=result}
 catch{if(current===version)error.value=true}
 finally{if(current===version)loading.value=false}
}
watch(()=>[props.projectId,props.discussionId,props.active],()=>{clearTimeout(activation);clearInterval(timer);version++;data.value={};error.value=false;if(props.active){loading.value=true;activation=setTimeout(load,250);timer=setInterval(load,60000)}},{immediate:true})
onBeforeUnmount(()=>{version++;clearTimeout(activation);clearInterval(timer)})
</script>
<style scoped>
.translation-chat-heading{min-width:0;display:flex;flex-direction:column;gap:6px;user-select:text;cursor:text}.translation-chat-heading__title{display:flex;align-items:baseline;gap:8px;min-width:0;flex-wrap:nowrap;font-size:14px;font-weight:700;line-height:24px}.translation-chat-heading__title strong{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:inherit}.translation-chat-heading__title :deep(.chat-project-fields-entry){font:inherit!important;line-height:24px;height:auto;min-height:24px;color:inherit;padding:0}.translation-chat-heading__meta{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap;font-size:12px;line-height:22px;color:#475569}.translation-chat-heading__direction{min-width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.translation-chat-heading__meta time{white-space:nowrap}.translation-chat-heading__meta .el-button{padding:0;margin:0;height:auto;min-height:22px;font-size:12px}
</style>
<style>.translation-chat-directions{max-width:calc(100vw - 32px);box-sizing:border-box}.translation-chat-directions ul{max-height:320px;overflow:auto;margin:0;padding-left:20px;line-height:1.8;overflow-wrap:anywhere}</style>
<style scoped>.translation-chat-heading__service{max-width:100%;overflow-wrap:anywhere;white-space:normal}</style>
