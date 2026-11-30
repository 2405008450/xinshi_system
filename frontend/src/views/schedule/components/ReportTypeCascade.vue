<template>
 <div ref="scroller" class="report-type-cascade" aria-label="逐级选择任务类型">
  <section v-for="(column,level) in columns" :key="level" class="report-type-cascade-column" :aria-label="`${level+1}级分类`">
   <div class="cascade-level-heading">{{level+1}}级分类</div>
   <div v-for="node in column" :key="node.key" class="report-type-cascade-node" :class="{'is-active':active[level]===node.key}" :draggable="!!node.value" @mouseenter="expand(node,level)" @dragstart="event=>node.value&&emit('drag',event,node.value)">
    <el-checkbox v-if="node.value" :model-value="modelValue.includes(node.value)" :aria-label="node.path.join(' / ')" @update:model-value="checked=>emit('toggle',node.value,checked)" />
    <span v-else class="cascade-checkbox-space" />
    <button type="button" class="cascade-node-label" :aria-label="node.children.length?`展开${node.path.join(' / ')}下级`:node.path.join(' / ')" :aria-expanded="node.children.length?active[level]===node.key:undefined" @click="select(node,level)">{{node.label}}<span v-if="node.children.length" aria-hidden="true">›</span></button>
    <el-button v-if="removable&&node.value" link type="danger" :aria-label="`移出常见：${node.path.join(' / ')}`" title="移出常见" @click="emit('remove',node.value)">×</el-button>
   </div>
  </section>
 </div>
</template>
<script setup>
import {computed,nextTick,ref,watch} from 'vue'
import {buildReportTypeTree} from '@/utils/reportTypeCatalog'
const props=defineProps({options:{type:Array,default:()=>[]},modelValue:{type:Array,default:()=>[]},removable:Boolean,resetKey:Number})
const emit=defineEmits(['toggle','drag','remove'])
const active=ref([]),scroller=ref(),tree=computed(()=>buildReportTypeTree(props.options))
const columns=computed(()=>{
 const result=[tree.value];let siblings=tree.value
 for(const key of active.value){const node=siblings.find(item=>item.key===key);if(!node?.children.length)break;result.push(node.children);siblings=node.children}
 return result
})
function expand(node,level){if(active.value[level]===node.key)return;active.value=[...active.value.slice(0,level),node.key];if(node.children.length)nextTick(()=>scroller.value?.scrollTo({left:scroller.value.scrollWidth,behavior:'smooth'}))}
function select(node,level){expand(node,level);if(!node.children.length&&node.value)emit('toggle',node.value,!props.modelValue.includes(node.value))}
watch(()=>props.resetKey,()=>{active.value=[];nextTick(()=>scroller.value?.scrollTo({left:0}))})
</script>
<style scoped>.report-type-cascade{width:100%;box-sizing:border-box}.report-type-cascade-column{box-sizing:border-box}.cascade-level-heading{position:sticky;top:0;z-index:1;padding:6px 10px;background:#f8fafc;border-bottom:1px solid #e2e8f0;color:#64748b;font-size:12px}</style>
<style scoped>
.report-type-cascade{display:flex;max-width:100%;overflow-x:auto;border:1px solid #e2e8f0;border-radius:4px;background:#fff}.report-type-cascade-column{flex:0 0 166px;min-width:0;max-height:280px;overflow-y:auto;border-right:1px solid #e2e8f0}.report-type-cascade-column:last-child{border-right:0}.report-type-cascade-node{display:flex;align-items:center;gap:4px;min-height:36px;padding:2px 6px}.report-type-cascade-node.is-active{background:#eff6ff}.report-type-cascade-node:has(.cascade-node-label:hover){background:#f1f5f9}.cascade-node-label{display:flex;align-items:center;justify-content:space-between;gap:4px;flex:1;min-width:0;border:0;padding:5px 0;background:transparent;text-align:left;font:inherit;font-size:13px;color:#334155;white-space:normal;overflow-wrap:anywhere;cursor:pointer}.cascade-node-label>span{flex:none;color:#64748b}.report-type-cascade-node :deep(.el-checkbox){height:28px;margin-right:0}.report-type-cascade-node :deep(.el-checkbox__label){display:none}.cascade-checkbox-space{width:14px;flex:none}
</style>
