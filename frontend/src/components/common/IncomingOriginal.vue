<template>
  <el-button link type="primary" :title="label||'只读查看整张流水截图'" :loading="loading" @click.stop="preview">
    {{label||(compact?row.image.slice(0,8):'查看流水截图')}}{{row.transaction_no?' · 第'+row.transaction_no+'笔':''}}
  </el-button>
  <DraggableFormDialog v-if="withResults&&visible" :model-value="visible" append-to-body destroy-on-close
    width="min(1320px, calc(100vw - 32px))" top="5vh" help-scope="none"
    :title="'流水截图与提取结果'+(row.transaction_no?' · 第'+row.transaction_no+'笔':'')"
    @update:model-value="value=>{if(!value)close()}">
    <div class="receipt-compare">
      <div class="receipt-photo">
        <el-image v-if="original" :src="original" :preview-src-list="[original]" preview-teleported
          :infinite="false" fit="contain" alt="流水截图，点击放大"/>
        <span v-else role="status">{{imageError||'正在加载流水截图…'}}</span>
      </div>
      <div class="receipt-result">
        <strong>本笔流水</strong>
        <p>{{row.payer||row.ocr_payer_text||'户名待核实'}} · {{row.currency}} {{row.amount??row.ocr_income??row.possible_income??'金额待核实'}}
          · {{row.at?(row.date_only?row.at.slice(0,10):formatBusinessDateTime(row.at)):partialTransactionTime(row)||'交易时间待核实'}}</p>
        <p v-if="row.transaction_remark">摘要 {{row.transaction_remark}}</p>
        <template v-if="!row.manager_id">
          <strong>截图提取结果{{focusLine>0?' · 第 '+focusLine+' 行':''}}</strong>
          <p v-if="sourceError" role="alert">{{sourceError}}</p>
          <IncomingSourceTable v-else-if="table" :table="table" :line-map="emptyMap" :focus-line="focusLine" :can-confirm="false"/>
          <p v-else role="status">正在读取已保存的提取结果…</p>
        </template>
        <p v-else>仅显示本笔已授权的流水信息。</p>
      </div>
    </div>
  </DraggableFormDialog>
  <ElImageViewer v-else-if="original" teleported :url-list="[original]" :infinite="false" @close="close"/>
</template>

<script setup>
import {computed,onBeforeUnmount,ref,shallowRef,watch} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import IncomingSourceTable from './IncomingSourceTable.vue'
import {sourceTableRequest} from '@/utils/incomingSourceRow'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {partialTransactionTime} from '@/utils/incomingOcr'
import {ElImageViewer,ElMessage} from 'element-plus'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'

const props=defineProps({row:{type:Object,required:true},compact:Boolean,label:String,withResults:Boolean})
const visible=ref(false),table=shallowRef(null),sourceError=ref(''),imageError=ref('')
const emptyMap=new Map()
const focusLine=computed(()=>props.row.archived_override?props.row.line:props.row.boc_evidence?.time_line||props.row.source_line||props.row.line)
async function readSource(signal){
  const query=sourceTableRequest(props.row)
  if(!query){sourceError.value='没有对应版本的提取原表';return}
  try{
    const result=await api.get(query.url,{params:query.params,signal})
    if(signal.aborted)return
    if(result?.rows?.length)table.value=result
    else sourceError.value='当前截图没有可显示的提取原表'
  }catch(e){
    if(!signal.aborted)sourceError.value=getLocalizedErrorMessage(e,'提取结果读取失败')
  }
}
const emit=defineEmits(['viewing'])
const original=ref(''),loading=ref(false)
let request
function close(){
  request?.abort()
  loading.value=false
  if(original.value)URL.revokeObjectURL(original.value)
  if(visible.value||original.value)emit('viewing',false)
  visible.value=false
  table.value=null
  imageError.value=sourceError.value=''
  original.value=''
}
watch(()=>[props.row.receipt,props.row.image,props.row.line,props.row.manager_id,props.row.source_event].join('/'),close)
onBeforeUnmount(close)
async function preview(){
  close()
  const {receipt,image,line,manager_id}=props.row
  const controller=request=new AbortController()
  loading.value=true
  if(props.withResults){
    visible.value=true
    emit('viewing',true)
    if(!manager_id)void readSource(controller.signal)
  }
  try{
    const config={responseType:'blob',signal:controller.signal,timeout:60000}
    const result=manager_id
      ?await api.get(`/incoming-assignments/${receipt}/${image}/${line}/original`,{...config,params:{manager_id}})
      :await api.get('/editor-screenshots/'+image,{...config,screenshotIds:[image]})
    if(controller.signal.aborted)return
    const blob=result.data??result
    if(!blob.type?.startsWith('image/'))throw new Error('原截图不可用')
    original.value=URL.createObjectURL(blob)
    if(!props.withResults)emit('viewing',true)
  }catch(e){
    if(controller.signal.aborted)return
    imageError.value=getLocalizedErrorMessage(e,'无法读取该笔流水原图')
    if(!props.withResults)ElMessage.error(imageError.value)
  }finally{
    if(request===controller)loading.value=false
  }
}
</script>

<style scoped>
.receipt-compare{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:16px;height:68vh;min-height:0}
.receipt-photo{background:#f1f5f9;display:grid;place-items:center;min-height:0;grid-template-rows:minmax(0,1fr);grid-template-columns:minmax(0,1fr)}
.receipt-photo .el-image{height:100%;width:100%}
.receipt-result{min-width:0;overflow:auto;line-height:1.55;overflow-wrap:anywhere}
.receipt-result p{margin:4px 0 12px}
.receipt-result :deep(.source-table){margin-top:8px}
.receipt-result :deep(.table-scroll){max-height:40vh}
@media(max-width:760px){
  .receipt-compare{grid-template-columns:1fr;grid-template-rows:26vh minmax(0,1fr);gap:8px}
}
</style>
