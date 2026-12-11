<template>
  <WindowPopover v-if="available && displayOrderNo" ref="popover" v-model:visible="visible" :title="title" trigger="click" placement="bottom-start" :width="760" :show-arrow="false" :z-index="zIndex" :popper-options="viewportOptions" popper-class="chat-project-fields-popover" @show="load" @hide="loader.cancel()">
    <template #reference><el-button class="chat-project-fields-entry" link :loading="resolving" :aria-label="`查看项目详情 ${displayOrderNo}`" :title="`点击订单号查看项目详情：${displayOrderNo}`" @mousedown.stop @dblclick.stop @click="raise"><span>{{displayOrderNo}}</span></el-button></template>
    <div ref="panel">
      <AssociatedProjectDetailPanel v-if="target" :source-type="target.sourceType" :project-id="target.projectId" :state="state" :title="title" :show-header="false" @retry="load" />
      <el-alert v-else-if="contextError" :title="contextError" type="error" :closable="false"><el-button link @click="resolve">重试</el-button></el-alert>
      <span v-else>正在读取关联项目…</span>
    </div>
  </WindowPopover>
</template>
<script setup>
import {computed,defineAsyncComponent,nextTick,onBeforeUnmount,reactive,ref,watch} from 'vue'
import WindowPopover from '@/components/common/WindowPopover.vue'
import {chatRequest} from '@/api/projectChat'
import {fetchAssociatedProject} from '@/api/associatedProjectDetail'
import {associatedProjectTypes,createAssociatedProjectLoader} from '@/utils/associatedProjectDetail'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import {loadChatProjectContext} from '@/utils/chatProjectContext'
const AssociatedProjectDetailPanel=defineAsyncComponent(()=>import('@/components/project/AssociatedProjectDetailPanel.vue'))
const props=defineProps({projectId:String,projectType:String,orderNo:String,hideTranslationDiscussion:Boolean,active:{type:Boolean,default:true}})
const visible=ref(false),target=ref(null),resolving=ref(false),contextError=ref(''),zIndex=ref(100020),popover=ref(),panel=ref()
const contextOrderNo=ref('')
const displayOrderNo=computed(()=>/^[A-Z]{2}-\d{6}-\d+/i.test(props.orderNo||'')?props.orderNo:contextOrderNo.value)
const state=reactive({loading:false,detail:null,error:'',extras:{}})
const loader=createAssociatedProjectLoader(fetchAssociatedProject,value=>Object.assign(state,value))
const available=computed(()=>props.active&&!!props.projectId&&!(props.hideTranslationDiscussion&&props.projectType==='discussion'&&target.value?.sourceType==='translation')&&(!!target.value||resolving.value||!!contextError.value))
const title=computed(()=>target.value?`${associatedProjectTypes[target.value.sourceType]}项目详情`:'项目详情')
const viewportOptions={modifiers:[{name:'preventOverflow',options:{rootBoundary:'viewport',altAxis:true,tether:false,padding:16}}]}
let activation,sequence=0
function raise(event){zIndex.value=Math.max(100020,chatOverlayZIndex(event.currentTarget))}
function load(){if(target.value)return loader.load(target.value)}
async function resolve(){
  const serial=++sequence;contextError.value='';target.value=null;resolving.value=false;contextOrderNo.value=''
  if(!props.active||!props.projectId)return
  if(Object.hasOwn(associatedProjectTypes,props.projectType)){target.value={sourceType:props.projectType,projectId:props.projectId};return}
  if(props.projectType!=='discussion')return
  resolving.value=true
  try{
    const path=`conversations/discussion/${props.projectId}/project-context`
    const data=await loadChatProjectContext(path,()=>chatRequest(path))
    if(serial!==sequence)return
    if(data.project&&Object.hasOwn(associatedProjectTypes,data.project.type)){target.value={sourceType:data.project.type,projectId:data.project.id};contextOrderNo.value=data.project.orderNo||''}
    if(visible.value)void load()
  }catch(e){if(serial===sequence)contextError.value=e.detail||e.message||'关联项目读取失败'}
  finally{if(serial===sequence)resolving.value=false}
}
watch(()=>[props.projectId,props.projectType,props.active],()=>{
  visible.value=false;loader.cancel();clearTimeout(activation);sequence++
  target.value=null;resolving.value=false;contextError.value=''
  if(props.active)activation=setTimeout(resolve,400)
},{immediate:true})
const observer=new ResizeObserver(()=>nextTick(()=>{if(visible.value)popover.value?.popperRef?.popperInstanceRef?.update()}))
watch(panel,node=>{observer.disconnect();if(node)observer.observe(node)},{flush:'post'})
onBeforeUnmount(()=>{sequence++;clearTimeout(activation);loader.cancel();observer.disconnect()})
</script>
<style scoped>
.chat-project-fields-entry.el-button{height:20px;min-height:20px;padding:0 4px 0 0;margin:0;font-size:12px;vertical-align:top;gap:3px;color:#42637e}.chat-project-fields-entry :deep(>span){display:inline-flex;align-items:center;gap:3px}.chat-project-fields-entry .el-icon{font-size:14px}
</style>
<style>.chat-project-fields-popover{width:min(760px,calc(100vw - 32px))!important;max-width:calc(100vw - 32px);text-align:left;white-space:normal}</style>
