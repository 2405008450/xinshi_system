<template><div class="multi-report-projects"><el-select v-model="kind" clearable placeholder="全部项目类型" @change="search(query)"><el-option v-for="type in types" :key="type" :value="type" :label="type"/></el-select><el-select :model-value="keys" multiple filterable remote clearable :remote-method="search" :loading="loading" placeholder="可输入“标注/口译/笔译/招聘”叠加订单号、名称等多关键词" @visible-change="value=>value&&search(query)" @update:model-value="select"><el-option v-for="row in allOptions" :key="key(row)" :value="key(row)" :label="`${row.order_no} · ${row.project_name}`"/></el-select><small>支持空格分隔的多关键词模糊搜索，例如“标注 广东”；各关键词同时匹配。可不选具体项目。选择后自动带入订单号、项目名称和客户；仅此类工作报告允许同一单元格包含多个项目。</small><div v-for="row in modelValue" :key="key(row)" class="multi-project-preview">{{row.order_no}} · {{row.project_name}} · {{row.client_short_name||row.client_name||'未登记客户'}}</div></div></template>
<script setup>
import {computed,onBeforeUnmount,ref} from 'vue'
import {ElMessage} from 'element-plus'
import {meetingProjects} from '@/api/meetings'
const props=defineProps({modelValue:{type:Array,default:()=>[]}}),emit=defineEmits(['update:modelValue'])
const types=['笔译项目','口译项目','标注项目','招聘项目'],kind=ref(''),query=ref(''),rows=ref([]),loading=ref(false)
const key=row=>`${row.project_type}:${row.id}`,keys=computed(()=>props.modelValue.map(key)),allOptions=computed(()=>[...new Map([...props.modelValue,...rows.value].map(row=>[key(row),row])).values()])
let timer,controller,sequence=0
function search(keyword){keyword=String(keyword||'');query.value=keyword;clearTimeout(timer);controller?.abort();const id=++sequence;const run=async()=>{controller=new AbortController();loading.value=true;try{const results=await Promise.all((kind.value?[kind.value]:types).map(type=>{const terms=keyword.trim().split(/\s+/u).filter(Boolean);const labels=[type,type.replace('项目','')];const selected=terms.filter(term=>types.some(t=>t===term||t.replace('项目','')===term));if(selected.length&&!selected.every(term=>labels.includes(term)))return {items:[]};return meetingProjects(type,terms.filter(term=>!selected.includes(term)).join(' '),controller.signal)}));if(id===sequence)rows.value=results.flatMap(result=>result.items)}catch(e){if(id===sequence&&e.code!=='ERR_CANCELED')ElMessage.error('项目搜索失败，请重试')}finally{if(id===sequence)loading.value=false}};if(keyword)timer=setTimeout(run,400);else run()}
function select(values){emit('update:modelValue',values.map(value=>allOptions.value.find(row=>key(row)===value)).filter(Boolean))}
onBeforeUnmount(()=>{controller?.abort();clearTimeout(timer);sequence++})
</script>
<style scoped>.multi-report-projects{display:flex;flex-direction:column;gap:8px;width:100%}.multi-report-projects small{color:#64748b;line-height:1.6}.multi-project-preview{font-size:12px;white-space:normal}</style>
