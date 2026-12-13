<template>
  <DraggableFormDialog v-model="visible" title="重新提取工作量" append-to-body destroy-on-close
    class="recount-orders" width="min(1250px, calc(100vw - 32px))" top="5vh"
    :before-close="closeDialog" :close-on-click-modal="false">
    <template #usage>选择订单并提取，核对原值和新值后再确认。只更新我司统计中成功取得的项目，其他统计保持不变。</template>
    <DocumentExtractionOptions v-model="mode" v-model:count-options="options" :disabled="busy" />
    <p v-if="localRequired">
      本机文件请授权读取。可多选文件或选择共同的上级文件夹，同名文件按相对路径匹配。
      <input type="file" multiple :disabled="busy" aria-label="授权本机文件" @change="choose" />
      <input type="file" webkitdirectory multiple :disabled="busy" aria-label="授权本机文件夹" @change="choose" />
    </p>
    <p v-if="certificate" class="recount-note">{{ mode==='full' ? '凯琛留学教育 · 自动判断文件类型二级和份数，红字项目请人工核实。' : 'B 模式不识别证件。需重判文件类型二级和份数时请选择 A 模式。' }}</p>
    <p class="recount-note">我司统计按「原值 → 新值」展示。未取得的数值保留原值。已拆页、汇总行和文件夹请到原文件订单处理。</p>
    <el-table :data="rows" border row-key="id" size="small" max-height="50vh">
      <el-table-column width="50" fixed>
        <template #header><el-checkbox aria-label="全选可提取订单" :disabled="busy || !available.length"
          :model-value="available.length > 0 && selected.length === available.length"
          :indeterminate="selected.length > 0 && selected.length < available.length"
          @change="value => available.forEach(row => row.checked = value)" /></template>
        <template #default="{row}"><el-checkbox v-model="row.checked" :disabled="busy || !!row.blocked || row.saved"
          :aria-label="'选择 ' + row.number" /></template>
      </el-table-column>
      <el-table-column label="订单号 / 原文路径" min-width="240">
        <template #default="{row}"><b>{{ row.number }}</b><div>{{ row.path || row.name || '未登记路径' }}</div></template>
      </el-table-column>
      <el-table-column label="提取结果" min-width="185">
        <template #default="{row}">
          <span :class="{problem:row.error}">{{ row.blocked || row.error || (row.values && !row.saved ? changes(row).length || categoryChanged(row) ? '待核对' : '无变化' : row.status || '待提取') }}</span>
          <EmbeddedImageReport :report="row.images" />
          <details v-if="row.ocr"><summary>核对 OCR 文字</summary><pre>{{ row.ocr }}</pre></details>
        </template>
      </el-table-column>
      <el-table-column v-if="certificate && mode==='full'" label="文件类型二级" min-width="193">
        <template #default="{row}">
          <small v-if="row.type==='project' && !row.fileId">将按原文路径补建项目文件记录</small>
          <div>原值 {{ row.previous?.category || '—' }}</div>
          <CertificateField v-if="row.certificate" v-model="row.certificate" :disabled="busy || row.saved" />
        </template>
      </el-table-column>
      <el-table-column v-for="metric in metrics" :key="metric.key" :label="metric.label" min-width="104">
        <template #default="{row}">
          {{ row.before?.[metric.key] ?? '—' }}
          <template v-if="certificate && metric.key==='documents' && row.values?.documents != null && mode==='full' && !row.saved">
            → <el-input-number v-model="row.values.documents" size="small" style="width:76px" :min="1" :max="9999999999"
                :precision="0" :controls="false" :disabled="busy" :aria-label="row.number + ' 新份数'" />
          </template>
          <strong v-else-if="row.values?.[metric.key] != null" :class="{changed:row.before?.[metric.key] !== row.values[metric.key]}"> → {{ row.values[metric.key] }}</strong>
        </template>
      </el-table-column>
    </el-table>
    <template #footer>
      <div class="recount-footer">
        <span>已选 {{ selected.length }} 单，待更新 {{ pending.length }} 单{{ progress }}</span>
        <el-button :disabled="saving" @click="closeDialog()">关闭</el-button>
        <el-button v-if="extracting" @click="controller?.abort()">停止提取</el-button>
        <el-button :loading="extracting" :disabled="busy || !selected.length" @click="extract">开始提取</el-button>
        <el-button type="primary" :loading="saving" :disabled="busy || !pending.length" @click="save">确认更新（{{ pending.length }}）</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { getProject } from '@/api/projects'
import { getProjectFilesByProject } from '@/api/projectFiles'
import { getSubOrder } from '@/api/subOrders'
import { getWordCountMatrix, patchWordCountMatrix } from '@/api/wordCountMatrices'
import { inspectSingleSharedSource, uploadDocumentCount, waitForDocumentCount } from '@/api/documentWordCounts'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { countPathKey } from '@/utils/translationFileCounts'
import { isCertificateClient } from '@/utils/translationCertificate'
import { documentCountOptions, folderExtractionValues, folderExtractionMetrics } from '@/utils/folderExtraction'
import { normalizeWordCountMatrix } from '@/utils/wordCountMatrix'
import DocumentExtractionOptions from '@/components/common/DocumentExtractionOptions.vue'
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import CertificateField from '@/components/common/CertificateField.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'

const emit = defineEmits(['saved'])
const visible=ref(false), rows=ref([]), mode=ref('full'), options=ref({}), certificate=ref(false)
const extracting=ref(false), saving=ref(false), progress=ref(''), files=ref([])
const busy=computed(()=>extracting.value || saving.value)
const available=computed(()=>rows.value.filter(r=>!r.blocked && !r.saved))
const selected=computed(()=>available.value.filter(r=>r.checked))
const pending=computed(()=>selected.value.filter(r=>r.values && !r.error && (changes(r).length || categoryChanged(r))))
const metrics=computed(()=>folderExtractionMetrics(mode.value))
const shared = path => countPathKey(path).startsWith('//')
const desktop = () => window.xinshiDesktop?.inspectSingleTranslationSource
const localRequired=computed(()=>available.value.some(r=>!shared(r.path) && !(rows.value.length===1 && desktop() && r.path)))
let controller, generation=0
function closeDialog(done) {
  if(saving.value)return
  generation++
  controller?.abort()
  extracting.value=false
  rows.value=[]
  files.value=[]
  if(done)done()
  else visible.value=false
}
onBeforeUnmount(()=>{ generation++; controller?.abort() })
function resetPreview(){
  for(const row of available.value) Object.assign(row,{status:'',error:'',values:null,certificate:null,images:null,ocr:''})
  progress.value=''
}
watch([mode,options],resetPreview,{flush:'sync'})
function choose(event){
  files.value=Array.from(event.target.files || [])
  event.target.value=''
  resetPreview()
}
function entry(order, type, file) {
  const path = (file?.storage_path || order.originalStoragePath || order.networkFilePath || '').trim()
  const blocked = order.pageSplit?.role ? '已拆页' : order.folderInfo || order.wordCountMatrixSource==='suborder_aggregate'
    ? '请在文件订单操作' : path==='同上一级订单' ? '请在上级订单操作' : ''
  return {id:order.id,type,path,blocked,number:order.subOrderNo || order.orderNo,
    name:order.subProjectName || order.sourceFileName || order.projectName, fileId:file?.id,
    previous:file ? {category:file.file_type_secondary} : order.certificate,
    before:normalizeWordCountMatrix(order.wordCountMatrix).company, checked:false}
}
async function open(orders, project, type='suborder'){
  const version=++generation
  mode.value='full'; options.value={}; files.value=[]; progress.value=''
  try {
    let list
    if(type==='project'){
      const [detail,group]=await Promise.all([getProject(project.id),getProjectFilesByProject(project.id,{skip:0,limit:1})])
      project=detail
      list=[entry(detail,type,group?.[0])]
    }else if(orders.length===1){
      const detail=await getSubOrder(orders[0].id)
      if(project.listProjection || !project.clientShortName)project=await getProject(detail.parentProjectId || project.id)
      list=[entry({...orders[0],...detail},type)]
    }else list=orders.map(row=>entry(row,type))
    if(version!==generation)return
    certificate.value=isCertificateClient(project)
    rows.value=list
    if(list.length===1 && !list[0].blocked) list[0].checked=true
    visible.value=true
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'读取订单原文路径失败'))}
}
function localFile(row){
  const path=countPathKey(row.path || row.name)
  const matches=files.value.filter(file=>{
    const relative=countPathKey(file.webkitRelativePath || file.name)
    return path===relative || path.endsWith('/'+relative) || (rows.value.length===1 && countPathKey(row.name)===relative)
  })
  if(matches.length!==1)throw Error('未找到唯一匹配的文件，请核对路径和文件名')
  if(selected.value.some(other=>other!==row && countPathKey(other.path || other.name)!==path &&
    countPathKey(other.path || other.name).endsWith('/'+countPathKey(matches[0].webkitRelativePath || matches[0].name))))
    throw Error('存在同名文件，请选择共同的上级文件夹')
  return matches[0]
}
async function extract(){
  if(busy.value)return
  const version=generation
  controller=new AbortController()
  const {signal}=controller
  const targets=selected.value
  const settings=documentCountOptions(mode.value,options.value,certificate.value)
  extracting.value=true
  resetPreview()
  try{
    for(const [i,row] of targets.entries()){
      if(signal.aborted)break
      progress.value='，正在提取 '+(i+1)+' / '+targets.length
      row.status='读取原文中'
      try{
        let task
        if(shared(row.path))task=await inspectSingleSharedSource(row.path,signal,settings)
        else {
          let file
          if(rows.value.length===1 && desktop() && row.path){
            const source=await desktop()(row.path)
            if(!source?.bytes)throw Error(source?.message || '未授权读取原文')
            file=new File([source.bytes],source.name)
          }else file=localFile(row)
          task=await uploadDocumentCount([file],signal,settings)
        }
        if(!task.job_id)throw Error(task.message || '无法读取原文')
        const [result]=await waitForDocumentCount(task.job_id,signal)
        if(signal.aborted)break
        if(result?.status!=='counted')throw Error(result?.message || '未取得有效统计')
        const current=await getWordCountMatrix(row.type,row.id)
        if(current.page_split || current.source==='suborder_aggregate')throw Error('订单状态已变化，请刷新')
        if(Object.keys(current.simple_requirement_word_count_matrix || {}).length)throw Error('含简单需求追加工作量，请单独核对')
        row.before=normalizeWordCountMatrix(current).company
        row.values=folderExtractionValues(result,mode.value)
        if(mode.value==='pages_only' && certificate.value && row.before.documents!=null)delete row.values.documents
        row.images=result.embedded_images
        row.ocr=result.ocr_text
        row.certificate=result.certificate
        if(certificate.value && mode.value==='full' && !row.certificate)throw Error('未取得证件分类，请确认统计服务已更新')
        if(row.certificate && row.type==='project' && !row.fileId && !row.path)throw Error('请先登记母订单原文路径')
        row.status=''
      }catch(error){row.error=signal.aborted?'已停止':getLocalizedErrorMessage(error,error.message || '提取失败')}
    }
  }finally{
    if(version===generation){
      for(const row of targets)if(!row.values && !row.error)row.status='已停止'
      extracting.value=false;progress.value=''
    }
  }
}
function categoryChanged(row){
  return row.certificate &&
    (row.certificate.category!==row.previous?.category || (row.type==='suborder' && !!row.certificate.review!==!!row.previous?.review))
}
function changes(row){
  return Object.entries(row.values || {}).filter(([key,value])=>value!=null && row.before[key]!==value)
    .map(([metric_type,value])=>({scope:'entity',dimension:'company',metric_type,value,expected_value:row.before[metric_type]}))
}
async function save(){
  if(busy.value)return
  const version=generation
  const targets=pending.value
  saving.value=true
  let count=0
  try{
    for(const row of targets){
      if(!visible.value || generation!==version)break
      try{
        const data={changes:changes(row),expected_path:row.path}
        if(categoryChanged(row))Object.assign(data,{certificate:row.certificate,project_file_id:row.fileId,expected_category:row.previous?.category || null})
        await patchWordCountMatrix(row.type,row.id,data)
        row.saved=true; row.checked=false; row.status='已更新'; count++
        window.dispatchEvent(new CustomEvent('translation-word-count-saved',{detail:{entityType:row.type,entityId:row.id}}))
      }catch(error){row.error=getLocalizedErrorMessage(error,'保存失败，请重新提取')}
    }
    if(count)emit('saved')
    progress.value='，已更新 '+count+' 单，失败 '+(targets.length-count)+' 单'
  }finally{saving.value=false}
}
defineExpose({open})
</script>

<style scoped>
:global(.el-dialog.recount-orders){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.recount-orders .el-dialog__body){flex:1;min-height:0;overflow:auto}
:global(.recount-orders .el-dialog__footer),:global(.recount-orders .el-dialog__header){flex:none}
.recount-footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:8px}
.recount-footer span{margin-right:auto}
.recount-note{font-size:13px;line-height:1.5}
.changed{color:var(--el-color-primary)}
.problem{color:#c62828}
pre{max-height:130px;overflow:auto;white-space:pre-wrap}
</style>
