<template>
 <component :is="settingsMode?'section':WindowPopover" ref="popoverRef" v-model:visible="visible" title="选择任务／项目类型" trigger="click" placement="right-start" :fallback-placements="['right-start','right-end','left-start','left-end']" :popper-options="sidePosition" :width="popoverWidth" :disabled="disabled" popper-class="report-type-selector-popover">
  <template #reference><div ref="trigger" role="button" :tabindex="disabled?-1:0" class="report-type-trigger" :aria-disabled="disabled" :aria-label="label" @keydown.enter.self.prevent="!disabled&&(visible=!visible)" @keydown.space.self.prevent="!disabled&&(visible=!visible)"><span v-if="!modelValue.length" class="type-placeholder">必填：选择任务类型</span><span v-for="value in modelValue" :key="value" class="type-chip"><span>{{display(value)}}</span><button v-if="!disabled" type="button" class="type-chip-remove" :aria-label="'移除类型：'+display(value)" title="移除此类型" @mousedown.stop @click.stop="removeType(value)">×</button></span><span v-if="!disabled">⌄</span></div></template>
  <!-- 搜索词和临时勾选由选择器管理，避免全局草稿在搜索结果挂载时恢复旧勾选。 -->
  <section class="report-type-selector" data-auto-draft="off">
   <div class="type-picker-nav"><div class="type-group-tabs" role="tablist" aria-label="任务类型目录"><button type="button" role="tab" :aria-selected="activeGroup==='mine'" aria-label="我的常用任务/项目类型" @click="activeGroup='mine'">我的常用</button><button type="button" role="tab" :aria-selected="activeGroup==='all'" aria-label="全部常用任务/项目类型" @click="activeGroup='all'">全部常用</button></div><el-input v-model="keyword" clearable placeholder="跨级搜索，空格分隔多个词" aria-label="跨级搜索任务类型" @keyup.enter="locate" /></div>
   <div v-if="settingsMode" class="type-view-tools"><el-button size="small" :type="managing?'primary':'default'" @click="managing=!managing">{{managing?'完成整理':'整理选项'}}</el-button><el-checkbox v-model="showHidden" @change="saveDisplayPreference">显示隐藏选项</el-checkbox></div>
   <div v-if="keyword.trim()" ref="searchResults" class="report-type-search-results"><strong>搜索结果（{{searchRows.length}}）</strong><div v-for="option in searchRows" :key="option.value" class="type-option"><el-checkbox :model-value="draft.includes(option.value)" @update:model-value="value=>toggle(option.value,value)">{{option.label}}</el-checkbox></div><el-empty v-if="!searchRows.length" :image-size="72" :description="activeGroup==='mine'?'我的常用中没有匹配，可切换全部常用':'未找到匹配类型'" /></div>
   <div v-show="!keyword.trim()" class="type-group-content" @scroll="lockHorizontalScroll">
    <div v-show="activeGroup==='mine'" class="type-favorite-drop" data-type-group="mine" @dragover.prevent @drop.prevent="drop"><p v-if="!myRows.length">{{settingsMode?'从“全部常用”勾选后，点击“将所选加入我的常用”。':'可在工作报告→帮助→设置中添加我的常用类型。'}}</p><ReportTypeCascade v-else ref="mineCascade" :options="myRows" :model-value="draft" :reset-key="openCount" :preferences="preferences.mine" :managing="managing" :show-hidden="showHidden" :initial-state="initialStates.mine" removable @toggle="toggle" @drag="drag" @remove="removeFavorite" @preferences-change="value=>changePreferences('mine',value)" /></div>
    <div v-show="activeGroup==='all'" data-type-group="all"><ReportTypeCascade ref="allCascade" :options="allRows" :model-value="draft" :reset-key="openCount" :preferences="preferences.all" :managing="managing" :show-hidden="showHidden" :initial-state="initialStates.all" @toggle="toggle" @drag="drag" @preferences-change="value=>changePreferences('all',value)" /></div>
   </div>
   <CollapsibleHint><p class="type-cascade-hint">{{managing?'勾选整理对象后移动、隐藏或恢复；不改变分类层级和报告内容。':'鼠标移至名称展开下级；勾选需要使用的分类。'}}</p></CollapsibleHint>
   <el-alert v-if="error" :title="error" type="warning" :closable="false" />
   <footer><el-checkbox v-if="settingsMode" v-model="preferences.remember" @change="rememberChanged">下次打开保持本次关闭状态</el-checkbox><div class="type-selection-summary"><span>已选{{draft.length}}项</span><el-button link :disabled="!draft.length" @click="draft=[]">清空所选</el-button><el-button v-if="settingsMode" :disabled="!draft.length||saving" @click="addFavorites(draft)">将所选加入我的常用</el-button></div><div class="type-picker-actions"><el-button @click="emit('create');if(!settingsMode)visible=false">新增自定义分类</el-button><template v-if="!settingsMode"><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="confirm">确认选择</el-button></template></div></footer>
  </section>
 </component>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import WindowPopover from '@/components/common/WindowPopover.vue'
import {computed,nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {flattenReportTypes,filterReportTypes,reportTypeSelectionError,buildReportTypeTree} from '@/utils/reportTypeCatalog'
import {defaultTypePreferences,readTypePreferences,writeTypePreferences,preferenceTree,visibleTypeValues} from '@/utils/reportTypePreferences'
import {saveReportCommonTypes} from '@/api/tasks'
import ReportTypeCascade from './ReportTypeCascade.vue'
const props=defineProps({modelValue:{type:Array,default:()=>[]},categories:{type:Object,default:()=>({})},rows:{type:Array,default:()=>[]},commonTypes:{type:Array,default:()=>[]},disabled:Boolean,label:String,settingsMode:Boolean})
const emit=defineEmits(['commit','create','common-change'])
const visible=ref(false),draft=ref([]),keyword=ref(''),activeGroup=ref('mine'),favorites=ref(props.commonTypes),saving=ref(false),error=ref(''),showHidden=ref(false),managing=ref(false)
const preferences=ref(defaultTypePreferences()),initialStates=ref({}),mineCascade=ref(),allCascade=ref(),searchResults=ref(),openCount=ref(0)
const popoverRef=ref(),trigger=ref(),popoverWidth=ref(560)
const sidePosition={modifiers:[{name:'flip',enabled:false},{name:'preventOverflow',options:{padding:12,altAxis:true,tether:false}}]}
let preferenceOwner='',repositionFrame=null
function updatePopoverPosition(){
 if(!visible.value)return
 nextTick(()=>{
  if(repositionFrame!==null)window.cancelAnimationFrame(repositionFrame)
  repositionFrame=window.requestAnimationFrame(()=>{
   repositionFrame=null
   popoverRef.value?.popperRef?.popperInstanceRef?.update?.()
  })
 })
}
watch(()=>props.commonTypes,value=>favorites.value=value)
const options=computed(()=>flattenReportTypes(props.categories,props.rows)),allRows=computed(()=>options.value.filter(row=>!row.historical)),myRows=computed(()=>options.value.filter(option=>!option.retired&&favorites.value.includes(option.value)))
const searchRows=computed(()=>{const source=activeGroup.value==='mine'?myRows.value:allRows.value;const values=visibleTypeValues(preferenceTree(buildReportTypeTree(source),preferences.value[activeGroup.value],showHidden.value));const byValue=new Map(source.map(option=>[option.value,option]));return filterReportTypes(values.map(value=>byValue.get(value)).filter(Boolean),keyword.value)})
const display=value=>options.value.find(option=>option.value===value)?.label||value.replaceAll('::',' / ')
function persist(){try{writeTypePreferences(localStorage,preferenceOwner,preferences.value);window.dispatchEvent(new CustomEvent('work-report-type-preferences-changed',{detail:{owner:preferenceOwner}}))}catch{error.value='本机设置未能保存，请检查浏览器存储空间后重试。'}}
function open(){popoverWidth.value=Math.min(560,Math.max(280,window.innerWidth-(trigger.value?.getBoundingClientRect().right||0)-24));preferenceOwner=localStorage.getItem('user_id')||'anonymous';preferences.value=readTypePreferences(localStorage,preferenceOwner);const state=preferences.value.remember?preferences.value.snapshot:null;draft.value=[...props.modelValue];keyword.value=typeof state?.keyword==='string'?state.keyword:'';activeGroup.value=state?.activeGroup==='all'?'all':'mine';showHidden.value=preferences.value.showHidden;managing.value=props.settingsMode&&state?.managing===true;initialStates.value=state?.cascades||{};error.value='';openCount.value++}
function saveCloseState(){if(!preferenceOwner)return;preferences.value=readTypePreferences(localStorage,preferenceOwner);if(preferences.value.remember)preferences.value.snapshot={activeGroup:activeGroup.value,keyword:keyword.value,showHidden:showHidden.value,managing:managing.value,cascades:{mine:mineCascade.value?.getState(),all:allCascade.value?.getState()}};else preferences.value.snapshot=null;persist()}
function pageHide(){if(visible.value)saveCloseState()}
watch(visible,value=>{if(value){open();window.addEventListener('pagehide',pageHide);updatePopoverPosition()}else{window.removeEventListener('pagehide',pageHide);saveCloseState()}},{flush:'sync'})
watch([keyword,activeGroup,managing,showHidden,error],()=>{if(visible.value)updatePopoverPosition()})
function changePreferences(group,value){preferences.value={...preferences.value,[group]:value};persist()}
function saveDisplayPreference(){preferences.value.showHidden=showHidden.value;persist()}
function rememberChanged(){if(!preferences.value.remember)preferences.value.snapshot=null;persist()}
function toggle(value,checked){draft.value=checked?[...new Set([...draft.value,value])]:draft.value.filter(item=>item!==value)}
function removeType(value){if(props.disabled)return;draft.value=props.modelValue.filter(item=>item!==value);emit('commit',[...draft.value]);visible.value=false}
function lockHorizontalScroll(event){if(event.target.scrollLeft)event.target.scrollLeft=0}
function locate(){searchResults.value?.querySelector('input')?.focus()}
function confirm(){const reason=reportTypeSelectionError(draft.value);if(reason){error.value=reason;return}emit('commit',[...draft.value]);visible.value=false}
async function addFavorites(values){if(saving.value)return;saving.value=true;error.value='';try{const result=await saveReportCommonTypes([...new Set([...favorites.value,...values])]);favorites.value=result.paths;emit('common-change',result.paths);window.dispatchEvent(new CustomEvent('work-report-category-created'));activeGroup.value='mine'}catch(e){error.value=e.detail||'保存常用类型失败'}finally{saving.value=false}}
async function removeFavorite(value){if(saving.value)return;saving.value=true;try{const result=await saveReportCommonTypes(favorites.value.filter(item=>item!==value));favorites.value=result.paths;emit('common-change',result.paths);window.dispatchEvent(new CustomEvent('work-report-category-created'))}catch(e){error.value=e.detail||'更新常用类型失败'}finally{saving.value=false}}
function drag(event,value){event.dataTransfer.setData('application/json',JSON.stringify(draft.value.includes(value)?draft.value:[value]))}
function drop(event){try{const values=JSON.parse(event.dataTransfer.getData('application/json'));if(Array.isArray(values)&&values.every(value=>options.value.some(row=>row.value===value)))addFavorites(values)}catch{}}
function reloadPreferences(){if(!visible.value)return;preferences.value=readTypePreferences(localStorage,preferenceOwner);showHidden.value=preferences.value.showHidden}
onMounted(()=>{window.addEventListener('work-report-type-preferences-changed',reloadPreferences);window.addEventListener('storage',reloadPreferences);if(props.settingsMode){open();visible.value=true}})
defineExpose({addType(value){draft.value=[...new Set([...draft.value,value])]}})
onBeforeUnmount(()=>{window.removeEventListener('work-report-type-preferences-changed',reloadPreferences);window.removeEventListener('storage',reloadPreferences);if(repositionFrame!==null)window.cancelAnimationFrame(repositionFrame);window.removeEventListener('pagehide',pageHide);if(visible.value)saveCloseState()})
</script>
<style>
.el-popover.app-window-popover.report-type-selector-popover{max-width:calc(100vw - 24px);max-height:min(620px,calc(100vh - 24px))}
.report-type-selector-popover .app-window-popover__body{display:flex;flex-direction:column;overflow:hidden}
.report-type-selector-popover .app-window-popover__body>.report-type-selector{flex:1 1 auto;min-height:0;overflow:hidden}
.report-type-selector{display:flex;flex-direction:column;min-width:0;gap:8px}.type-picker-nav{display:flex;align-items:center;gap:8px;flex:none}.type-group-tabs{display:flex;flex:none;border:1px solid #cbd5e1;border-radius:4px;overflow:hidden}.type-group-tabs button{padding:7px 9px;border:0;background:#fff;color:#475569;font-size:12px;cursor:pointer;white-space:nowrap}.type-group-tabs button[aria-selected="true"]{background:#334155;color:#fff}.type-picker-nav>.el-input{flex:1;min-width:0}.type-view-tools{display:flex;align-items:center;gap:12px;flex-wrap:wrap;flex:none}.type-view-tools .el-checkbox{height:28px}
.type-group-content{flex:1 1 auto;min-height:0;overflow-x:hidden;overflow-y:auto}.report-type-search-results{flex:1 1 auto;min-height:0;overflow:auto}.report-type-search-results .el-empty{padding:16px 0}.report-type-selector footer{flex:none;display:flex;flex-direction:column;align-items:stretch;gap:6px;border-top:1px solid #dbe3ed;padding-top:8px}.report-type-selector footer>.el-checkbox{height:26px}.type-selection-summary,.type-picker-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.type-picker-actions{justify-content:flex-end}.type-selection-summary .el-button,.type-picker-actions .el-button{margin-left:0}.type-cascade-hint{margin:0;font-size:12px;color:#64748b}.type-option{display:flex;align-items:center;justify-content:space-between;padding:5px 8px}.type-option .el-checkbox{height:auto;min-height:30px;white-space:normal}.type-option .el-checkbox__label{white-space:normal;overflow-wrap:anywhere}.type-favorite-drop{min-height:70px;border:1px dashed #cbd5e1;padding:8px;box-sizing:border-box}.report-type-trigger{display:flex;align-items:center;flex-wrap:wrap;gap:5px;width:100%;min-height:36px;text-align:left;border:1px solid #cbd5e1;border-radius:4px;background:#fff;padding:5px;cursor:pointer}.report-type-trigger:disabled{background:#f1f5f9;cursor:default;color:#475569}.type-chip{font-size:12px;background:#eff6ff;color:#0369a1;padding:3px 5px;border-radius:3px}.type-placeholder{color:#94a3b8;font-size:12px}
</style>
<style>.report-type-trigger[aria-disabled=true]{background:#f1f5f9;cursor:default;color:#475569}.report-type-trigger .type-chip{position:relative;max-width:100%;box-sizing:border-box;padding:5px 25px 5px 6px;white-space:normal;overflow-wrap:anywhere}.type-chip-remove{position:absolute;right:3px;top:3px;width:19px;height:20px;padding:0;border:0;border-radius:3px;background:transparent;color:#0369a1;font-size:18px;line-height:20px;cursor:pointer}.type-chip-remove:hover,.type-chip-remove:focus-visible{background:#dbeafe;outline:1px solid #93c5fd}</style>
