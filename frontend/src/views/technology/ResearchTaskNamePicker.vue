<template>
  <WindowPopover v-model:visible="visible" title="任务名称" trigger="click" placement="bottom-start" :width="760">
    <template #reference><button type="button" class="task-cascade-trigger" aria-label="选择任务名称" :disabled="disabled"><span><template v-for="(part,index) in modelValue" :key="index"><span v-if="index"> / </span><span :data-unsaved-field="fields[index]" :data-unsaved-label="labels[index]">{{ part }}</span></template><span v-if="!modelValue.length" class="task-cascade-placeholder">选择一级任务，再选择或自定义二级、三级任务</span></span><span aria-hidden="true">⌄</span></button></template>
    <div class="research-task-cascade" aria-label="逐级选择任务名称">
      <section v-for="(column,index) in columns" :key="index" :aria-label="labels[index]">
        <strong>{{ labels[index] }}</strong>
        <button v-for="name in column" :key="name" type="button" :aria-label="name" :class="{'is-selected':draft[index]===name}" @click="choose(index,name)">{{ name }}<span v-if="index<maxDepth-1" aria-hidden="true"> ›</span></button>
        <template v-if="index>0"><el-input v-model="custom[index]" :aria-label="`自定义${labels[index]}`" :placeholder="`输入${labels[index]}名称`" maxlength="300" @keyup.enter="add(index)" /><el-button size="small" :disabled="!custom[index]?.trim()" @click="add(index)">添加{{ labels[index] }}</el-button></template>
      </section>
    </div>
    <div class="task-cascade-footer"><span>{{ draft.join(' / ') }}</span><el-button @click="visible=false">取消</el-button><el-button type="primary" :disabled="!draft[0] || draft.length < minimumDepth" @click="confirm">确定</el-button></div>
  </WindowPopover>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import WindowPopover from '@/components/common/WindowPopover.vue'
const props=defineProps({modelValue:{type:Array,default:()=>[]},primary:{type:Array,required:true},paths:{type:Array,default:()=>[]},fields:{type:Array,default:()=>[]},minimumDepth:{type:Number,default:1},maxDepth:{type:Number,default:3},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const visible=ref(false),draft=ref([]),custom=ref(['','','']),localPaths=ref([])
const labels=['一级任务','二级任务','三级任务']
const columns=computed(()=>{
 const all=[...props.paths,...localPaths.value,props.modelValue]
 const result=[props.primary]
 for(let index=1;index<props.maxDepth;index++){
  if(!draft.value[index-1])break
  result.push([...new Set(all.filter(path=>draft.value.slice(0,index).every((part,i)=>path[i]===part)).map(path=>path[index]).filter(Boolean))])
 }
 return result
})
function open(){draft.value=[...props.modelValue];custom.value=['','','']}
watch(visible,value=>{if(value)open()},{flush:'sync'})
function choose(index,name){draft.value=[...draft.value.slice(0,index),name]}
function add(index){const value=custom.value[index]?.trim();if(!value)return;choose(index,value);localPaths.value.push([...draft.value]);custom.value[index]=''}
function confirm(){emit('update:modelValue',[...draft.value]);visible.value=false}
</script>
<style scoped>
.task-cascade-trigger{display:flex;align-items:center;justify-content:space-between;width:100%;min-height:36px;padding:7px 12px;border:1px solid var(--el-border-color);border-radius:4px;background:#fff;color:var(--el-text-color-regular);font:inherit;text-align:left;cursor:pointer}.task-cascade-trigger:focus-visible{outline:2px solid var(--el-color-primary)}.task-cascade-placeholder{color:var(--el-text-color-placeholder)}.research-task-cascade{display:flex;overflow-x:auto;max-height:min(440px,55vh)}.research-task-cascade section{flex:1;min-width:190px;padding:10px;border-right:1px solid var(--el-border-color);overflow-y:auto}.research-task-cascade strong{display:block;margin-bottom:10px}.research-task-cascade section>button:not(.el-button){display:block;width:100%;border:0;background:#fff;padding:9px;text-align:left;color:var(--el-text-color-regular);cursor:pointer}.research-task-cascade section>button.is-selected{background:var(--el-color-primary-light-9);color:var(--el-color-primary)}.research-task-cascade .el-input{margin-top:12px}.task-cascade-footer{display:flex;align-items:center;justify-content:flex-end;gap:8px;border-top:1px solid var(--el-border-color);padding-top:12px}.task-cascade-footer>span{flex:1;overflow-wrap:anywhere}
</style>
