<template>
 <div class="type-cascade-wrapper">
  <div v-if="managing" class="type-organize-tools"><span>整理已选 {{chosen.length}} 项</span><el-button size="small" :disabled="!chosen.length" @click="move('up')">上移</el-button><el-button size="small" :disabled="!chosen.length" @click="move('down')">下移</el-button><el-button size="small" :disabled="!chosen.length" @click="hide(true)">隐藏所选</el-button><el-button size="small" :disabled="!chosen.length" @click="hide(false)">恢复所选</el-button></div>
  <div ref="scroller" class="report-type-cascade" aria-label="逐级选择任务类型">
   <section v-for="(column,level) in columns" :key="level" class="report-type-cascade-column" :aria-label="`${level+1}级分类`">
    <div class="cascade-level-heading">{{level+1}}级分类</div>
    <div v-for="node in column" :key="node.key" class="report-type-cascade-node" :class="{'is-active':active[level]===node.key,'is-hidden-option':node.hidden}" :draggable="!managing&&!!node.value" @mouseenter="expand(node,level)" @dragstart="event=>!managing&&node.value&&emit('drag',event,node.value)">
     <el-checkbox v-if="managing" :model-value="chosen.includes(node.key)" :aria-label="`整理：${node.path.join(' / ')}`" @update:model-value="checked=>choose(node.key,checked)" />
     <el-checkbox v-else-if="node.value" :model-value="modelValue.includes(node.value)" :aria-label="node.path.join(' / ')" @update:model-value="checked=>emit('toggle',node.value,checked)" />
     <span v-else class="cascade-checkbox-space" />
     <button type="button" class="cascade-node-label" :aria-label="node.children.length?`展开${node.path.join(' / ')}下级`:node.path.join(' / ')" :aria-expanded="node.children.length?active[level]===node.key:undefined" @click="select(node,level)">{{node.label}}<small v-if="node.hidden">{{node.ownHidden?'已隐藏':'上级已隐藏'}}</small><span v-if="node.children.length" aria-hidden="true">›</span></button>
     <el-button v-if="removable&&node.value&&!managing" link type="danger" :aria-label="`移出常用：${node.path.join(' / ')}`" title="移出常用" @click="emit('remove',node.value)">×</el-button>
    </div>
    <span v-if="!column.length" class="cascade-empty">暂无可见选项</span>
   </section>
  </div>
 </div>
</template>
<script setup>
import {computed,nextTick,ref,watch} from 'vue'
import {buildReportTypeTree} from '@/utils/reportTypeCatalog'
import {orderTypeSelection,preferenceTree} from '@/utils/reportTypePreferences'
const props=defineProps({options:{type:Array,default:()=>[]},modelValue:{type:Array,default:()=>[]},removable:Boolean,resetKey:Number,preferences:{type:Object,default:()=>({order:{},hidden:[]})},managing:Boolean,showHidden:Boolean,initialState:Object})
const emit=defineEmits(['toggle','drag','remove','preferences-change'])
const active=ref([]),chosen=ref([]),scroller=ref(),sourceTree=computed(()=>buildReportTypeTree(props.options)),tree=computed(()=>preferenceTree(sourceTree.value,props.preferences,props.showHidden))
const columns=computed(()=>{const result=[tree.value];let siblings=tree.value;for(const key of active.value){const node=siblings.find(item=>item.key===key);if(!node?.children.length)break;result.push(node.children);siblings=node.children}return result})
function expand(node,level){if(active.value[level]===node.key)return;active.value=[...active.value.slice(0,level),node.key];if(node.children.length)nextTick(()=>scroller.value?.scrollTo({left:scroller.value.scrollWidth,behavior:'smooth'}))}
function choose(key,checked){chosen.value=checked?[...new Set([...chosen.value,key])]:chosen.value.filter(value=>value!==key)}
function select(node,level){expand(node,level);if(props.managing){choose(node.key,!chosen.value.includes(node.key));return}if(!node.children.length&&node.value)emit('toggle',node.value,!props.modelValue.includes(node.value))}
function move(direction){emit('preferences-change',orderTypeSelection(sourceTree.value,props.preferences,chosen.value,direction))}
function hide(value){const hidden=new Set(props.preferences.hidden||[]);for(const key of chosen.value)value?hidden.add(key):hidden.delete(key);emit('preferences-change',{...props.preferences,hidden:[...hidden]});chosen.value=[]}
function getState(){return {active:[...active.value],left:scroller.value?.scrollLeft||0,tops:[...(scroller.value?.children||[])].map(column=>column.scrollTop)}}
function restore(){const state=props.initialState||{};active.value=Array.isArray(state.active)?state.active.filter(key=>typeof key==='string'):[];chosen.value=[];nextTick(()=>{if(!scroller.value)return;scroller.value.scrollLeft=Number(state.left)||0;[...scroller.value.children].forEach((column,index)=>column.scrollTop=Number(state.tops?.[index])||0)})}
watch(()=>props.resetKey,restore,{immediate:true});watch(()=>props.managing,()=>chosen.value=[])
defineExpose({getState})
</script>
<style scoped>
.type-cascade-wrapper{min-width:0}.type-organize-tools{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px;font-size:12px}.type-organize-tools .el-button{margin-left:0}
.report-type-cascade{display:flex;width:100%;max-width:100%;box-sizing:border-box;overflow-x:auto;border:1px solid #e2e8f0;border-radius:4px;background:#fff}.report-type-cascade-column{flex:0 0 166px;min-width:0;max-height:clamp(160px,calc(100vh - 340px),280px);overflow-y:auto;border-right:1px solid #e2e8f0;box-sizing:border-box}.report-type-cascade-column:last-child{border-right:0}
.cascade-level-heading{position:sticky;top:0;z-index:1;padding:6px 10px;background:#f8fafc;border-bottom:1px solid #e2e8f0;color:#64748b;font-size:12px}.report-type-cascade-node{display:flex;align-items:center;gap:4px;min-height:36px;padding:2px 6px}.report-type-cascade-node.is-active{background:#eff6ff}.report-type-cascade-node:hover{background:#f1f5f9}.cascade-node-label{display:flex;align-items:center;justify-content:space-between;gap:4px;flex:1;min-width:0;border:0;padding:5px 0;background:transparent;text-align:left;font:inherit;font-size:13px;color:#334155;white-space:normal;overflow-wrap:anywhere;cursor:pointer}.cascade-node-label>span{flex:none;color:#64748b}.cascade-node-label small{font-size:10px;color:#a16207}.is-hidden-option .cascade-node-label{color:#94a3b8}.report-type-cascade-node :deep(.el-checkbox){height:28px;margin-right:0}.report-type-cascade-node :deep(.el-checkbox__label){display:none}.cascade-checkbox-space{width:14px;flex:none}.cascade-empty{display:block;color:#64748b;font-size:12px;padding:12px}
</style>
