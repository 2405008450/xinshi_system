<template>
  <el-config-provider :z-index="dialogZIndex+2">
  <DraggableFormDialog v-model="visible" :z-index="dialogZIndex" title="开发工作 · 搜索技术开发任务" width="min(960px, calc(100vw - 32px))" top="5vh" append-to-body class="report-development-picker">
    <div class="development-picker-search"><el-input v-model="keyword" clearable placeholder="任务编号、名称、具体任务、安排人；支持空格分隔多个关键词" aria-label="搜索报告开发任务" @keyup.enter="query=keyword" /><el-button @click="query=keyword">查询</el-button><el-button @click="keyword='';query='';page=1">重置</el-button><el-button @click="create">新增开发任务（自行填写）</el-button></div>
    <el-alert v-if="error" :title="error" type="warning" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-table :data="filtered.slice((page-1)*listPageSize,page*listPageSize)" v-loading="loading" border><el-table-column prop="task_no" label="任务编号" min-width="170" /><el-table-column prop="name" label="任务名称" min-width="200" /><el-table-column prop="content" label="具体任务" min-width="220" show-overflow-tooltip /><el-table-column prop="arranger_name" label="安排人" width="100" /><el-table-column label="操作" width="85"><template #default="{row}"><el-button link type="primary" @click="select(row)">选定</el-button></template></el-table-column></el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="filtered.length" layout="sizes, total,prev,pager,next"  @size-change="page=1"/>
    <template #footer><el-button @click="visible=false">关闭</el-button></template>
  </DraggableFormDialog>
  <TechnicalDevelopment v-if="creator" dialog-only :dialog-z-index="creatorZ" @close="creator=false" @saved="created" />
  </el-config-provider>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


const listPageSize = ref(20)
import {computed,defineAsyncComponent,onBeforeUnmount,ref,watch} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {getDevelopmentTasks} from '@/api/technicalDevelopment'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import {matchesSearchFields} from '@/utils/searchMatching'
const TechnicalDevelopment=defineAsyncComponent(()=>import('@/views/technology/TechnicalDevelopment.vue'))
const props=defineProps({modelValue:Boolean,dialogZIndex:{type:Number,default:100040}})
const emit=defineEmits(['update:modelValue','selected'])
const creatorZ=ref(100004)
function create(event){creatorZ.value=Math.max(props.dialogZIndex+4,chatOverlayZIndex(event.currentTarget)+4);creator.value=true}
const visible=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
const keyword=ref(''),query=ref(''),rows=ref([]),loading=ref(false),error=ref(''),page=ref(1),creator=ref(false)
useFilterSession("views/schedule/components/ReportDevelopmentPicker.vue", { keyword, query, page })

const filtered=computed(()=>rows.value.filter(row=>matchesSearchFields([row.task_no,row.name,row.content,row.arranger_name,row.executor_name],query.value)))
let timer,controller,sequence=0
watch(keyword,value=>{clearTimeout(timer);if(!value.trim())query.value='';else timer=setTimeout(()=>{query.value=value},400)})
watch(query,()=>{page.value=1})
watch(()=>props.modelValue,value=>{if(value){load()}else{sequence++;controller?.abort()}},{immediate:true})
async function load(){controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const data=await getDevelopmentTasks(controller.signal);if(current===sequence)rows.value=data.items||[]}catch(err){if(current===sequence&&!controller.signal.aborted)error.value=err.detail||'技术任务加载失败，请检查技术开发权限或重试'}finally{if(current===sequence)loading.value=false}}
function select(row){emit('selected',row);visible.value=false}
function created(row){creator.value=false;if(row?.id)select(row);else load()}
onBeforeUnmount(()=>{clearTimeout(timer);sequence++;controller?.abort()})
</script>
<style>.report-development-picker.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.report-development-picker .el-dialog__body{flex:1;min-height:0;overflow:auto}.report-development-picker .el-dialog__header,.report-development-picker .el-dialog__footer{flex:none}</style>
<style scoped>.development-picker-search{display:flex;gap:10px;margin-bottom:12px}.development-picker-search .el-input{flex:1;min-width:0}.el-pagination{margin-top:12px}</style>
