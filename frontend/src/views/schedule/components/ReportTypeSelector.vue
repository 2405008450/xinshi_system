<template>
 <el-popover v-model:visible="visible" title="选择任务／项目类型" trigger="click" placement="bottom-start" :width="560" :disabled="disabled" popper-class="report-type-selector-popover">
  <template #reference><button type="button" class="report-type-trigger" :disabled="disabled" :aria-label="label"><span v-if="!modelValue.length" class="type-placeholder">必填：选择任务类型</span><span v-for="value in modelValue" :key="value" class="type-chip">{{display(value)}}</span><span v-if="!disabled">⌄</span></button></template>
  <section class="report-type-selector">
   <el-input v-model="keyword" clearable placeholder="搜索任意层级名称，空格分隔多个关键词" aria-label="跨级搜索任务类型" @keyup.enter="locate" />
   <div v-if="keyword.trim()" ref="searchResults" class="report-type-search-results"><strong>搜索结果（{{searchRows.length}}）</strong><div v-for="option in searchRows" :key="option.value" class="type-option"><el-checkbox :model-value="draft.includes(option.value)" @update:model-value="value=>toggle(option.value,value)">{{option.label}}</el-checkbox></div><el-empty v-if="!searchRows.length" description="未找到匹配类型" /></div>
   <el-collapse v-else v-model="expanded" @scroll="lockHorizontalScroll">
    <el-collapse-item title="我的常见任务/项目类型" name="mine"><div class="type-favorite-drop" @dragover.prevent @drop.prevent="drop"><p v-if="!myRows.length">从下方“全部常见”多选后加入，也可拖入所选类型。</p><ReportTypeCascade v-else :options="myRows" :model-value="draft" :reset-key="openCount" removable @toggle="toggle" @drag="drag" @remove="removeFavorite" /></div></el-collapse-item>
    <el-collapse-item title="全部常见任务/项目类型" name="all"><p class="type-cascade-hint">鼠标移至分类名称即可展开下级，勾选需要使用的分类。</p><ReportTypeCascade :options="options.filter(row=>!row.historical)" :model-value="draft" :reset-key="openCount" @toggle="toggle" @drag="drag" /></el-collapse-item>
   </el-collapse>
   <el-alert v-if="error" :title="error" type="warning" :closable="false" />
   <footer><div class="type-selection-summary"><span>已选{{draft.length}}项</span><el-button link :disabled="!draft.length" @click="draft=[]">清空所选</el-button><el-button :disabled="!draft.length||saving" @click="addFavorites(draft)">将所选加入我的常见</el-button></div><div class="type-picker-actions"><el-button @click="emit('create');visible=false">新增自定义分类</el-button><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="confirm">确认选择</el-button></div></footer>
  </section>
 </el-popover>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {flattenReportTypes,filterReportTypes,reportTypeSelectionError} from '@/utils/reportTypeCatalog'
import {saveReportCommonTypes} from '@/api/tasks'
import ReportTypeCascade from './ReportTypeCascade.vue'
const props=defineProps({modelValue:{type:Array,default:()=>[]},categories:{type:Object,default:()=>({})},rows:{type:Array,default:()=>[]},commonTypes:{type:Array,default:()=>[]},disabled:Boolean,label:String})
const emit=defineEmits(['commit','create','common-change'])
const visible=ref(false),draft=ref([]),keyword=ref(''),expanded=ref(['mine']),favorites=ref(props.commonTypes),saving=ref(false),error=ref('')
const searchResults=ref()
const openCount=ref(0)
watch(()=>props.commonTypes,value=>favorites.value=value)
const options=computed(()=>flattenReportTypes(props.categories,props.rows))
const myRows=computed(()=>options.value.filter(option=>favorites.value.includes(option.value)))
const searchRows=computed(()=>filterReportTypes(options.value,keyword.value))
const display=value=>options.value.find(option=>option.value===value)?.label||value.replaceAll('::',' / ')
function open(){draft.value=[...props.modelValue];keyword.value='';error.value='';expanded.value=['mine'];openCount.value++}
watch(visible,value=>{if(value)open()},{flush:'sync'})
function toggle(value,checked){draft.value=checked?[...new Set([...draft.value,value])]:draft.value.filter(item=>item!==value)}
function lockHorizontalScroll(event){if(event.target.scrollLeft)event.target.scrollLeft=0}
function locate(){searchResults.value?.querySelector('input')?.focus()}
function confirm(){const reason=reportTypeSelectionError(draft.value);if(reason){error.value=reason;return}emit('commit',[...draft.value]);visible.value=false}
async function addFavorites(values){if(saving.value)return;saving.value=true;error.value='';try{const result=await saveReportCommonTypes([...new Set([...favorites.value,...values])]);favorites.value=result.paths;emit('common-change',result.paths);expanded.value=['mine']}catch(e){error.value=e.detail||'保存常见类型失败'}finally{saving.value=false}}
async function removeFavorite(value){if(saving.value)return;saving.value=true;try{const result=await saveReportCommonTypes(favorites.value.filter(item=>item!==value));favorites.value=result.paths;emit('common-change',result.paths)}catch(e){error.value=e.detail||'更新常见类型失败'}finally{saving.value=false}}
function drag(event,value){event.dataTransfer.setData('application/json',JSON.stringify(draft.value.includes(value)?draft.value:[value]))}
function drop(event){try{const values=JSON.parse(event.dataTransfer.getData('application/json'));if(Array.isArray(values)&&values.every(value=>options.value.some(row=>row.value===value)))addFavorites(values)}catch{}}
</script>
<style>
.report-type-selector-popover{max-width:calc(100vw - 32px)!important}
.report-type-selector-popover .app-window-popover__body>.report-type-selector{max-height:min(620px,calc(100vh - 180px))!important;overflow:hidden}
.report-type-selector{display:flex;flex-direction:column;min-width:0;max-height:min(620px,calc(100vh - 120px));gap:10px}
.report-type-selector>.el-collapse{min-height:0;overflow-x:hidden;overflow-y:auto}.report-type-search-results{min-height:0;overflow:auto}
.report-type-selector footer{flex:none;display:flex;flex-direction:column;align-items:stretch;gap:8px;border-top:1px solid #dbe3ed;padding-top:10px}
.type-selection-summary,.type-picker-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.type-picker-actions{justify-content:flex-end}.type-selection-summary .el-button,.type-picker-actions .el-button{margin-left:0}
.type-cascade-hint{margin:0 0 8px;font-size:12px;color:#64748b}
.type-option{display:flex;align-items:center;justify-content:space-between;padding:5px 8px}.type-option .el-checkbox{height:auto;min-height:30px;white-space:normal}.type-option .el-checkbox__label{white-space:normal;overflow-wrap:anywhere}
.type-favorite-drop{min-height:70px;border:1px dashed #cbd5e1;padding:8px;box-sizing:border-box}
.report-type-trigger{display:flex;align-items:center;flex-wrap:wrap;gap:5px;width:100%;min-height:36px;text-align:left;border:1px solid #cbd5e1;border-radius:4px;background:#fff;padding:5px;cursor:pointer}.report-type-trigger:disabled{background:#f1f5f9;cursor:default;color:#475569}
.type-chip{font-size:12px;background:#eff6ff;color:#0369a1;padding:3px 5px;border-radius:3px}.type-placeholder{color:#94a3b8;font-size:12px}
</style>
