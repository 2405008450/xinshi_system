<template><div class="multi-report-projects"><el-select v-model="kind" placeholder="选择项目类型" @change="search('')"><el-option v-for="type in types" :key="type" :value="type" :label="type"/></el-select><el-select :model-value="keys" multiple filterable remote clearable :remote-method="search" :loading="loading" placeholder="搜索并多选项目，可跨类型" @visible-change="value=>value&&search('')" @update:model-value="select"><el-option v-for="row in allOptions" :key="key(row)" :value="key(row)" :label="`${row.order_no} · ${row.project_name}`"/></el-select><small>可不选具体项目。选择后自动带入订单号、项目名称和客户；仅此类工作报告允许同一单元格包含多个项目。</small><div v-for="row in modelValue" :key="key(row)" class="multi-project-preview">{{row.order_no}} · {{row.project_name}} · {{row.client_short_name||row.client_name||'未登记客户'}}</div></div></template>
<script setup>
import {computed,onBeforeUnmount,ref} from 'vue'
import {ElMessage} from 'element-plus'
import {meetingProjects} from '@/api/meetings'
const props=defineProps({modelValue:{type:Array,default:()=>[]}}),emit=defineEmits(['update:modelValue'])
const types=['笔译项目','口译项目','标注项目','招聘项目'],kind=ref('笔译项目'),rows=ref([]),loading=ref(false)
const key=row=>`${row.project_type}:${row.id}`,keys=computed(()=>props.modelValue.map(key)),allOptions=computed(()=>[...new Map([...props.modelValue,...rows.value].map(row=>[key(row),row])).values()])
let timer,controller,sequence=0
function search(keyword){clearTimeout(timer);controller?.abort();const id=++sequence;const run=async()=>{controller=new AbortController();loading.value=true;try{const result=await meetingProjects(kind.value,keyword,controller.signal);if(id===sequence)rows.value=result.items}catch(e){if(id===sequence&&e.code!=='ERR_CANCELED')ElMessage.error('项目搜索失败，请重试')}finally{if(id===sequence)loading.value=false}};if(keyword)timer=setTimeout(run,400);else run()}
function select(values){emit('update:modelValue',values.map(value=>allOptions.value.find(row=>key(row)===value)).filter(Boolean))}
onBeforeUnmount(()=>{controller?.abort();clearTimeout(timer);sequence++})
</script>
<style scoped>.multi-report-projects{display:flex;flex-direction:column;gap:8px;width:100%}.multi-report-projects small{color:#64748b;line-height:1.6}.multi-project-preview{font-size:12px;white-space:normal}</style>
