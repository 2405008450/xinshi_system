<template>
 <el-popover v-model:visible="visible" title="选择任务／项目类型" trigger="click" placement="bottom-start" :width="760" :disabled="disabled" popper-class="report-type-selector-popover">
  <template #reference><button type="button" class="report-type-trigger" :disabled="disabled" :aria-label="label"><span v-if="!modelValue.length" class="type-placeholder">必填：选择任务类型</span><span v-for="value in modelValue" :key="value" class="type-chip">{{display(value)}}</span><span v-if="!disabled">⌄</span></button></template>
  <section class="report-type-selector">
   <el-input v-model="keyword" clearable placeholder="搜索任意层级名称，空格分隔多个关键词" aria-label="跨级搜索任务类型" @keyup.enter="locate" />
   <div v-if="keyword.trim()" ref="searchResults" class="report-type-search-results"><strong>搜索结果（{{searchRows.length}}）</strong><div v-for="option in searchRows" :key="option.value" class="type-option"><el-checkbox :model-value="draft.includes(option.value)" @update:model-value="value=>toggle(option.value,value)">{{option.label}}</el-checkbox></div><el-empty v-if="!searchRows.length" description="未找到匹配类型" /></div>
   <el-collapse v-else v-model="expanded">
    <el-collapse-item title="我的常见任务/项目类型" name="mine"><div class="type-favorite-drop" @dragover.prevent @drop.prevent="drop"><p v-if="!myRows.length">从下方“全部常见”多选后加入，也可拖入所选类型。</p><div v-for="option in myRows" :key="option.value" class="type-option"><el-checkbox :model-value="draft.includes(option.value)" @update:model-value="value=>toggle(option.value,value)">{{option.label}}</el-checkbox><el-button link type="danger" @click="removeFavorite(option.value)">移出常见</el-button></div></div></el-collapse-item>
    <el-collapse-item title="全部常见任务/项目类型" name="all"><div v-for="option in options.filter(row=>!row.historical)" :key="option.value" class="type-option" draggable="true" @dragstart="drag($event,option.value)"><el-checkbox :model-value="draft.includes(option.value)" @update:model-value="value=>toggle(option.value,value)">{{option.label}}</el-checkbox></div></el-collapse-item>
   </el-collapse>
   <el-alert v-if="error" :title="error" type="warning" :closable="false" />
   <footer><span>已选{{draft.length}}项</span><el-button link :disabled="!draft.length" @click="draft=[]">清空所选</el-button><el-button :disabled="!draft.length||saving" @click="addFavorites(draft)">将所选加入我的常见</el-button><el-button @click="emit('create');visible=false">新增自定义分类</el-button><el-button @click="visible=false">取消</el-button><el-button type="primary" @click="confirm">确认选择</el-button></footer>
  </section>
 </el-popover>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {flattenReportTypes,filterReportTypes,reportTypeSelectionError} from '@/utils/reportTypeCatalog'
import {saveReportCommonTypes} from '@/api/tasks'
const props=defineProps({modelValue:{type:Array,default:()=>[]},categories:{type:Object,default:()=>({})},rows:{type:Array,default:()=>[]},commonTypes:{type:Array,default:()=>[]},disabled:Boolean,label:String})
const emit=defineEmits(['commit','create','common-change'])
const visible=ref(false),draft=ref([]),keyword=ref(''),expanded=ref(['mine']),favorites=ref(props.commonTypes),saving=ref(false),error=ref('')
const searchResults=ref()
watch(()=>props.commonTypes,value=>favorites.value=value)
const options=computed(()=>flattenReportTypes(props.categories,props.rows))
const myRows=computed(()=>options.value.filter(option=>favorites.value.includes(option.value)))
const searchRows=computed(()=>filterReportTypes(options.value,keyword.value))
const display=value=>options.value.find(option=>option.value===value)?.label||value.replaceAll('::',' / ')
function open(){draft.value=[...props.modelValue];keyword.value='';error.value='';expanded.value=['mine']}
watch(visible,value=>{if(value)open()},{flush:'sync'})
function toggle(value,checked){draft.value=checked?[...new Set([...draft.value,value])]:draft.value.filter(item=>item!==value)}
function locate(){searchResults.value?.querySelector('input')?.focus()}
function confirm(){const reason=reportTypeSelectionError(draft.value);if(reason){error.value=reason;return}emit('commit',[...draft.value]);visible.value=false}
async function addFavorites(values){if(saving.value)return;saving.value=true;error.value='';try{const result=await saveReportCommonTypes([...new Set([...favorites.value,...values])]);favorites.value=result.paths;emit('common-change',result.paths);expanded.value=['mine']}catch(e){error.value=e.detail||'保存常见类型失败'}finally{saving.value=false}}
async function removeFavorite(value){if(saving.value)return;saving.value=true;try{const result=await saveReportCommonTypes(favorites.value.filter(item=>item!==value));favorites.value=result.paths;emit('common-change',result.paths)}catch(e){error.value=e.detail||'更新常见类型失败'}finally{saving.value=false}}
function drag(event,value){event.dataTransfer.setData('application/json',JSON.stringify(draft.value.includes(value)?draft.value:[value]))}
function drop(event){try{const values=JSON.parse(event.dataTransfer.getData('application/json'));if(Array.isArray(values)&&values.every(value=>options.value.some(row=>row.value===value)))addFavorites(values)}catch{}}
</script>
<style>.report-type-selector-popover .app-window-popover__body>.report-type-selector{max-height:min(620px,calc(100vh - 180px))!important;overflow:hidden}</style>
<style>.report-type-selector-popover{max-width:calc(100vw - 32px)!important}.report-type-selector{display:flex;flex-direction:column;max-height:min(620px,calc(100vh - 120px));gap:10px}.report-type-selector>.el-collapse,.report-type-search-results{min-height:0;overflow:auto}.report-type-selector footer{flex:none;border-top:1px solid #dbe3ed;padding-top:10px;display:flex;align-items:center;flex-wrap:wrap;gap:8px}.type-option{display:flex;align-items:center;justify-content:space-between;padding:5px 8px}.type-option .el-checkbox{height:auto;min-height:30px;white-space:normal}.type-option .el-checkbox__label{white-space:normal;overflow-wrap:anywhere}.type-favorite-drop{min-height:70px;border:1px dashed #cbd5e1;padding:8px}.report-type-trigger{display:flex;align-items:center;flex-wrap:wrap;gap:5px;width:100%;min-height:36px;text-align:left;border:1px solid #cbd5e1;border-radius:4px;background:#fff;padding:5px;cursor:pointer}.report-type-trigger:disabled{background:#f1f5f9;cursor:default;color:#475569}.type-chip{font-size:12px;background:#eff6ff;color:#0369a1;padding:3px 5px;border-radius:3px}.type-placeholder{color:#94a3b8;font-size:12px}</style>
