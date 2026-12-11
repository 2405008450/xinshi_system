<template>
  <DialogUsageInstructions v-if="resolvedScope==='local'" :title="effectiveTitle" :content="usage" @show="refreshContext" />
  <template v-else-if="resolvedScope!=='none'"><el-button :link="compact" :size="compact?'small':'default'" type="primary" :aria-label="contextTitle?contextTitle+'帮助':'当前页面帮助'" @mousedown.stop @click.stop="open"><el-icon><QuestionFilled /></el-icon><span>{{compact?'帮助':'页面帮助'}}</span></el-button><ModuleHelpDialog v-if="visible" v-model="visible" :context="context" :context-title="effectiveTitle" :dialog-z-index="dialogZIndex" /></template>
</template>
<script setup>
import {computed,defineAsyncComponent,inject,onBeforeUnmount,ref,watch} from 'vue'
import {routeLocationKey} from 'vue-router'
import {QuestionFilled} from '@element-plus/icons-vue'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import {resolveDialogHelpScope,dialogUsageContent} from '@/utils/dialogUsageHelp'
import DialogUsageInstructions from './DialogUsageInstructions.vue'
const ModuleHelpDialog=defineAsyncComponent(()=>import('./ModuleHelpDialog.vue'))
const props=defineProps({compact:Boolean,contextTitle:String,contextRoot:Object,helpScope:{type:String,default:'auto'}})
const route=inject(routeLocationKey,null),visible=ref(false),context=ref({}),dialogZIndex=ref(100100),localContext=ref({fields:[],buttons:[],tabs:[]}),rootTitle=ref('')
const effectiveTitle=computed(()=>props.contextTitle&&props.contextTitle!=='当前窗口'?props.contextTitle:rootTitle.value||(!props.compact&&route?.meta?.title)||'当前窗口')
const resolvedScope=computed(()=>props.contextRoot?resolveDialogHelpScope({scope:props.helpScope,title:effectiveTitle.value,classes:props.contextRoot.className,...localContext.value}):props.helpScope==='none'?'none':props.compact&&props.contextTitle?resolveDialogHelpScope({scope:props.helpScope,title:effectiveTitle.value}):'module')
const usage=computed(()=>dialogUsageContent({title:effectiveTitle.value,...localContext.value}))
function own(root,el){return !props.contextRoot||el.closest('.el-dialog')===root}
function collect(root,selector){return [...new Set([...root.querySelectorAll(selector)].filter(el=>own(root,el)&&el.getClientRects().length&&!el.closest('tbody,.app-window-header-meta,.app-window-controls')).map(el=>(el.getAttribute('aria-label')||el.textContent||'').replace(/\s+/g,' ').trim()).filter(t=>t&&t.length<100))].slice(0,60)}
function refreshContext(){
 const root=props.contextRoot;if(!root)return
 rootTitle.value=root.querySelector('.dialog-field-search-header__title,.el-dialog__title')?.textContent?.trim()||''
 const fields=[...root.querySelectorAll('.el-form-item')].filter(el=>own(root,el)&&el.getClientRects().length).map(el=>({label:el.querySelector(':scope > .el-form-item__label,:scope > label')?.textContent?.trim().replace(/[：:]$/,'')||'',required:el.classList.contains('is-required')})).filter(item=>item.label)
 localContext.value={fields:[...new Map(fields.map(field=>[field.label,field])).values()],tabs:collect(root,'[role=tab]'),buttons:collect(root,'button')}
}
let observer,timer
watch(()=>props.contextRoot,root=>{
 observer?.disconnect();clearTimeout(timer);refreshContext()
 if(root){observer=new MutationObserver(()=>{clearTimeout(timer);timer=setTimeout(refreshContext,100)});observer.observe(root,{childList:true,subtree:true})}
},{immediate:true,flush:'post'})
function open(event){
 const root=props.contextRoot||document.querySelector('.main-content')||document.body
 refreshContext()
 context.value={path:route?.path||'',title:route?.meta?.title||effectiveTitle.value||'当前模块',tabs:collect(root,'[role=tab]'),currentTabs:collect(root,'[role=tab][aria-selected=true]'),buttons:collect(root,'button'),fields:collect(root,'.el-form-item__label')};dialogZIndex.value=Math.max(100100,chatOverlayZIndex(event.currentTarget)+4);visible.value=true
}
onBeforeUnmount(()=>{observer?.disconnect();clearTimeout(timer)})
</script>
