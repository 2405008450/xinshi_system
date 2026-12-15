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
    <p class="recount-note">按原路径重新统计，目录包含子文件夹。只覆盖我司统计中成功取得的数值，文件、订单编号和文件类型保持不变。拆页订单需先撤销拆页。</p>
    <p v-if="hasBankRows" class="recount-note">银行流水沿用原版本。手动改选后，点击“确认更新”一并保存。</p>
    <p v-if="notice" class="problem">{{ notice }}</p>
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
          <span :class="{problem:row.error}">{{ row.blocked || row.error || (row.values && !row.saved ? hasChanges(row) ? '待核对' : '无变化' : row.status || '待提取') }}</span>
          <details v-if="row.results?.length" :open="row.results.length===1"><summary>{{ row.results.length }} 个文件</summary>
            <div v-for="(file,index) in row.results" :key="index">{{ file.name }} · 字数 {{ file.words ?? '—' }} · 页数 {{ file.pages ?? '—' }}
              <EmbeddedImageReport :report="file.embedded_images" />
            </div>
          </details>
          <details v-if="row.ocr"><summary>核对 OCR 文字</summary><pre>{{ row.ocr }}</pre></details>
        </template>
      </el-table-column>
      <el-table-column v-if="hasBankRows" label="银行流水版本" min-width="186">
        <template #default="{row}">
          <template v-if="row.certificate?.category === '银行流水'">
            <div v-if="changedVariant(row) && !row.saved">原值 {{ row.certificate.variant || '未选择' }}</div>
            <BankVariantSelect v-model="row.variant" :disabled="busy || !row.checked || row.saved || !!row.blocked" />
          </template>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column v-for="metric in metrics" :key="metric.key" :label="metric.label" min-width="104">
        <template #default="{row}">
          {{ row.before?.[metric.key] ?? '—' }}
          <strong v-if="row.values?.[metric.key] != null" :class="{changed:row.before?.[metric.key] !== row.values[metric.key]}"> → {{ row.values[metric.key] }}</strong>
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
import { getSubOrder, getSubOrdersByProject } from '@/api/subOrders'
import { getWordCountMatrix, patchWordCountMatrix } from '@/api/wordCountMatrices'
import { recountFiles } from '@/api/documentWordCounts'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { countPathKey, workloadTotals, recallOrders } from '@/utils/translationFileCounts'
import { bankVariantChange, certificateSelection, isCertificateClient } from '@/utils/translationCertificate'
import { notifyOrderCertificateSaved } from '@/utils/orderCertificateSync'
import BankVariantSelect from '@/components/common/BankVariantSelect.vue'
import { documentCountOptions, folderCountableFile, folderExtractionMetrics } from '@/utils/folderExtraction'
import { normalizeWordCountMatrix } from '@/utils/wordCountMatrix'
import DocumentExtractionOptions from '@/components/common/DocumentExtractionOptions.vue'
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'

const notice=ref('')
const emit = defineEmits(['saved'])
const visible=ref(false), rows=ref([]), mode=ref('full'), options=ref({}), certificate=ref(false)
const extracting=ref(false), saving=ref(false), progress=ref(''), files=ref([])
const busy=computed(()=>extracting.value || saving.value)
const available=computed(()=>rows.value.filter(r=>!r.blocked && !r.saved))
const selected=computed(()=>available.value.filter(r=>r.checked))
const hasBankRows=computed(()=>certificate.value && rows.value.some(row=>row.certificate?.category==='银行流水'))
const changedVariant=row=>certificate.value && bankVariantChange(row.certificate,row.variant,row.projectFileId)
const hasChanges=row=>changes(row).length>0 || changedVariant(row)
const pending=computed(()=>selected.value.filter(r=>r.values && !r.error && hasChanges(r)))
const metrics=computed(()=>folderExtractionMetrics(mode.value))
const shared = path => countPathKey(path).startsWith('//')
const desktop = () => window.xinshiDesktop?.inspectSingleTranslationSource
const localRequired=computed(()=>available.value.some(r=>!shared(r.path) && !(rows.value.length===1 && desktop() && folderCountableFile.test(r.path))))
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
  for(const row of available.value) Object.assign(row,{status:'',error:'',values:null,results:null,ocr:''})
  notice.value='';progress.value=''
}
watch([mode,options],resetPreview,{flush:'sync'})
function choose(event){
  files.value=Array.from(event.target.files || [])
  event.target.value=''
  resetPreview()
}
function entry(order, type, file) {
  const path = (file?.storage_path || order.originalStoragePath || order.networkFilePath || '').trim()
  const blocked = order.pageSplit?.role ? '已拆页' : order.wordCountMatrixSource==='suborder_aggregate'
    ? '请在文件订单操作' : path==='同上一级订单' ? '请在上级订单操作' : ''
  const original = certificateSelection(type === 'project'
    ? { category: file?.file_type === '证件类' ? file.file_type_secondary : null, variant: file?.bank_variant }
    : order.certificate)
  return {id:order.id,type,path,blocked,number:order.subOrderNo || order.orderNo,
    certificate:original, variant:original?.variant || null, projectFileId:file?.id, rootId:order.parentProjectId || order.id,
    name:order.subProjectName || order.sourceFileName || order.projectName,
    before:normalizeWordCountMatrix(order.wordCountMatrix).company, checked:false}
}
async function open(orders, project, type='suborder'){
  const version=++generation
  mode.value='full'; options.value={}; files.value=[]; progress.value=''
  try {
    let list
    notice.value=''
    if(type==='project'){
      project=await getProject(project.id)
      const [children,group]=await Promise.all([getSubOrdersByProject(project.id),
        getProjectFilesByProject(project.id,{skip:0,limit:1})])
      const root=entry(project,type,group?.[0])
      list=[root]
      if(children.length){
        if(!root.path)root.blocked='未登记母订单原文路径'
        list.push(...recallOrders(children,children).map(row=>entry(row,'suborder')))
      }
    }else{
      if(orders.length===1){
        const detail=await getSubOrder(orders[0].id)
        orders=[{...orders[0],...detail}]
        if(project.listProjection || !project.clientShortName)project=await getProject(detail.parentProjectId || project.id)
      }
      const hierarchy=orders.some(row=>row.folderInfo || row.wordCountMatrixSource==='suborder_aggregate' || row.subOrderCount || row.wordCountSubOrderCount)
      const all=hierarchy ? await getSubOrdersByProject(project.id) : orders
      list=recallOrders(all,orders).map(row=>entry(row,type))
      if(orders.length===1 && hierarchy && !list.some(row=>row.id===orders[0].id))
        list.unshift(entry(orders[0],type))
    }
    if(!list.length)return ElMessage.warning('未找到可重新统计的原文件订单')
    if(version!==generation)return
    certificate.value=isCertificateClient(project)
    rows.value=list
    for(const row of list)row.checked=!row.blocked
    visible.value=true
  }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'读取订单原文路径失败'))}
}
function localFile(row){
  const path=countPathKey(row.path || row.name)
  const folder=files.value.filter(file=>{
    const relative=countPathKey(file.webkitRelativePath)
    return relative && path.endsWith('/'+relative.split('/')[0])
  })
  if(folder.length)return folder
  const matches=files.value.filter(file=>{
    const relative=countPathKey(file.webkitRelativePath || file.name)
    return path===relative || path.endsWith('/'+relative) || (rows.value.length===1 && countPathKey(row.name)===relative)
  })
  if(matches.length!==1)throw Error('未找到唯一匹配的文件，请核对路径和文件名')
  if(selected.value.some(other=>other!==row && countPathKey(other.path || other.name)!==path &&
    countPathKey(other.path || other.name).endsWith('/'+countPathKey(matches[0].webkitRelativePath || matches[0].name))))
    throw Error('存在同名文件，请选择共同的上级文件夹')
  return [matches[0]]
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
    const counted=new Map()
    const known=new Set(rows.value.map(row=>countPathKey(row.path)))
    for(const [i,row] of targets.entries()){
      if(signal.aborted)break
      progress.value='，正在提取 '+(i+1)+' / '+targets.length
      row.status='读取原文中'
      try{
        let local
        if(!shared(row.path)){
          if(rows.value.length===1 && desktop() && folderCountableFile.test(row.path)){
            const source=await desktop()(row.path)
            if(!source?.bytes)throw Error(source?.message || '未授权读取原文')
            local=[new File([source.bytes],source.name)]
          }else local=localFile(row)
        }
        const key=countPathKey(row.path)
        row.results=counted.get(key) || await recountFiles(row.path,local,signal,settings)
        if(key)counted.set(key,row.results)
        if(key && !folderCountableFile.test(key)){
          const extra=[]
          for(const file of row.results){
            const name=countPathKey(file.name)
            const relative=local ? name.slice(name.indexOf('/')+1) : name
            const full=key+'/'+relative
            counted.set(full,[file])
            if(rows.value.length>1 && !known.has(full))extra.push(relative)
          }
          if(extra.length)notice.value=extra.length+' 个文件仅计入目录合计，未新增订单：'+extra.slice(0,5).join('、')
        }
        const values=workloadTotals(row.results,mode.value)
        if(signal.aborted)break
        const current=await getWordCountMatrix(row.type,row.id)
        if(signal.aborted)break
        if(current.page_split || current.source==='suborder_aggregate')throw Error('订单状态已变化，请刷新')
        if(Object.keys(current.simple_requirement_word_count_matrix || {}).length)throw Error('含简单需求追加工作量，请单独核对')
        row.before=normalizeWordCountMatrix(current).company
        row.values=values
        if(mode.value==='pages_only' && certificate.value && row.before.documents!=null)delete row.values.documents
        row.ocr=row.results.map(file=>file.ocr_text).filter(Boolean).join('\n')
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
        const data={changes:changes(row),expected_path:row.path,...changedVariant(row)}
        await patchWordCountMatrix(row.type,row.id,data)
        if(data.certificate){
          row.certificate=data.certificate
          notifyOrderCertificateSaved(row)
        }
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
