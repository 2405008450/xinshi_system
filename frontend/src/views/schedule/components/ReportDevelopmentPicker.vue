<template>
  <el-config-provider :z-index="dialogZIndex+2">
  <DraggableFormDialog v-model="visible" :z-index="dialogZIndex" title="开发工作 · 搜索技术开发任务" width="min(960px, calc(100vw - 32px))" top="5vh" append-to-body class="report-development-picker">
    <div class="development-picker-search">
      <el-input v-model="keyword" clearable placeholder="任务编号、名称、具体任务、执行人、安排人；支持空格分隔多个关键词" aria-label="搜索报告开发任务" @keyup.enter="query=keyword" />
      <el-button @click="query=keyword">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
      <el-button @click="create">新增开发任务（自行填写）</el-button>
    </div>
    <div class="development-picker-scope">
      <span class="development-picker-scope__text">
        <template v-if="!showAll">
          默认仅显示执行人为本人的任务（当前 {{ filtered.length }} 条<template v-if="hiddenCount > 0">，已隐藏其他执行人 {{ hiddenCount }} 条</template>）
        </template>
        <template v-else>
          当前已显示全部开发任务（共 {{ filtered.length }} 条）
        </template>
      </span>
      <el-button v-if="!showAll" link type="primary" @click="showAll = true">
        展开全部显示<template v-if="allMatched.length > 0">（共 {{ allMatched.length }} 条）</template>
      </el-button>
      <el-button v-else link type="primary" @click="showAll = false">仅看执行人为本人的任务</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="warning" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-table :data="filtered.slice((page-1)*listPageSize,page*listPageSize)" v-loading="loading" border>
      <el-table-column prop="task_no" label="任务编号" min-width="160" />
      <el-table-column prop="name" label="任务名称" min-width="180" />
      <el-table-column prop="content" label="具体任务" min-width="200" show-overflow-tooltip />
      <el-table-column prop="executor_name" label="执行人" width="110" show-overflow-tooltip />
      <el-table-column prop="arranger_name" label="安排人" width="95" />
      <el-table-column label="操作" width="80"><template #default="{row}"><el-button link type="primary" @click="select(row)">选定</el-button></template></el-table-column>
      <template #empty>
        <div class="development-picker-empty">
          <span>{{ !showAll && hiddenCount > 0 ? `暂无执行人为本人的匹配任务（已隐藏其他执行人 ${hiddenCount} 条）` : '暂无匹配的技术开发任务' }}</span>
          <el-button v-if="!showAll && hiddenCount > 0" type="primary" link @click="showAll = true">展开全部显示</el-button>
        </div>
      </template>
    </el-table>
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
import {isCurrentUserDevelopmentExecutor} from '@/utils/workReportForm'
const TechnicalDevelopment=defineAsyncComponent(()=>import('@/views/technology/TechnicalDevelopment.vue'))
const props=defineProps({modelValue:Boolean,dialogZIndex:{type:Number,default:100040}})
const emit=defineEmits(['update:modelValue','selected'])
const creatorZ=ref(100004)
function create(event){creatorZ.value=Math.max(props.dialogZIndex+4,chatOverlayZIndex(event.currentTarget)+4);creator.value=true}
const visible=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
const keyword=ref(''),query=ref(''),rows=ref([]),loading=ref(false),error=ref(''),page=ref(1),creator=ref(false),showAll=ref(false)
const currentUserId=ref(''),currentUserName=ref('')
useFilterSession("views/schedule/components/ReportDevelopmentPicker.vue", { keyword, query, page })

function syncCurrentUser(){
  currentUserId.value=String(localStorage.getItem('user_id')||'').trim()
  currentUserName.value=String(localStorage.getItem('full_name')||localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'').trim()
}
function isMyExecuted(row){
  return isCurrentUserDevelopmentExecutor(row,{userId:currentUserId.value,userName:currentUserName.value})
}
function resetFilters(){
  keyword.value=''
  query.value=''
  showAll.value=false
  page.value=1
}

const allMatched=computed(()=>rows.value.filter(row=>matchesSearchFields([row.task_no,row.name,row.content,row.arranger_name,row.executor_name,...(row.allocations||[]).map(item=>item?.executor_name)],query.value)))
const myMatched=computed(()=>allMatched.value.filter(isMyExecuted))
const filtered=computed(()=>showAll.value?allMatched.value:myMatched.value)
const hiddenCount=computed(()=>Math.max(0,allMatched.value.length-myMatched.value.length))
let timer,controller,sequence=0
watch(keyword,value=>{clearTimeout(timer);if(!value.trim())query.value='';else timer=setTimeout(()=>{query.value=value},400)})
watch([query,showAll],()=>{page.value=1})
watch(()=>props.modelValue,value=>{if(value){syncCurrentUser();showAll.value=false;page.value=1;load()}else{sequence++;controller?.abort()}},{immediate:true})
async function load(){syncCurrentUser();controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const data=await getDevelopmentTasks(controller.signal);if(current===sequence)rows.value=[...(data.items||[])].reverse()}catch(err){if(current===sequence&&!controller.signal.aborted)error.value=err.detail||'技术任务加载失败，请检查技术开发权限或重试'}finally{if(current===sequence)loading.value=false}}
function select(row){emit('selected',row);visible.value=false}
function created(row){creator.value=false;if(row?.id)select(row);else load()}
onBeforeUnmount(()=>{clearTimeout(timer);sequence++;controller?.abort()})
</script>
<style>.report-development-picker.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.report-development-picker .el-dialog__body{flex:1;min-height:0;overflow:auto}.report-development-picker .el-dialog__header,.report-development-picker .el-dialog__footer{flex:none}</style>
<style scoped>.development-picker-search{display:flex;gap:10px;margin-bottom:10px}.development-picker-search .el-input{flex:1;min-width:0}.development-picker-scope{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:6px 12px;margin-bottom:12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;font-size:13px;color:#475569}.development-picker-empty{display:flex;flex-direction:column;align-items:center;gap:6px;padding:12px 0;color:#64748b}.el-pagination{margin-top:12px}</style>
