<template><el-button :link="compact" :size="compact?'small':'default'" type="primary" :aria-label="contextTitle?contextTitle+'帮助':'当前页面帮助'" @mousedown.stop @click.stop="open"><el-icon><QuestionFilled /></el-icon><span>{{compact?'帮助':'页面帮助'}}</span></el-button><ModuleHelpDialog v-if="visible" v-model="visible" :context="context" :context-title="contextTitle" :dialog-z-index="dialogZIndex" /></template>
<script setup>
import {defineAsyncComponent,inject,ref} from 'vue'
import {routeLocationKey} from 'vue-router'
import {QuestionFilled} from '@element-plus/icons-vue'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
const ModuleHelpDialog=defineAsyncComponent(()=>import('./ModuleHelpDialog.vue'))
const props=defineProps({compact:Boolean,contextTitle:String,contextRoot:Object})
const route=inject(routeLocationKey,null),visible=ref(false),context=ref({}),dialogZIndex=ref(100100)
function labels(root,selector){return [...new Set([...root.querySelectorAll(selector)].filter(el=>el.getClientRects().length&&!el.closest('tbody,.el-overlay')).map(el=>(el.getAttribute('aria-label')||el.textContent||'').replace(/\s+/g,' ').trim()).filter(text=>text&&text.length<100))].slice(0,60)}
function open(event){const root=props.contextRoot||document.querySelector('.main-content')||document.body
 const collect=(selector)=>props.contextRoot?[...new Set([...root.querySelectorAll(selector)].filter(el=>el.getClientRects().length&&!el.closest('tbody')).map(el=>(el.getAttribute('aria-label')||el.textContent||'').replace(/\s+/g,' ').trim()).filter(t=>t&&t.length<100))].slice(0,60):labels(root,selector)
 context.value={path:route?.path||'',title:route?.meta?.title||props.contextTitle||'当前模块',tabs:collect('[role=tab]'),currentTabs:collect('[role=tab][aria-selected=true]'),buttons:collect('button'),fields:collect('.el-form-item__label')};dialogZIndex.value=Math.max(100100,chatOverlayZIndex(event.currentTarget)+4);visible.value=true
}
</script>
