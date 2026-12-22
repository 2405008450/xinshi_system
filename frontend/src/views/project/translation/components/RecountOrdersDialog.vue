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
    <p class="recount-note">按原路径重新统计，目录包含子文件夹。只覆盖我司统计中成功取得的数值，文件和订单编号保持不变。拆页订单需先撤销拆页。</p>
    <p v-if="certificate" class="recount-note">{{ mode==='full' ? '自动填入文件类型二级，请核对红字项。混合身份证文件会列出待拆页码，点击“确认更新”时生成下级子订单。' : 'B 模式保留原文件类型二级。' }}银行流水沿用原版本，可手动改选。</p>
    <p v-if="notice" class="problem">{{ notice }}</p>
    <FolderSummaryRefresh v-if="visible && summaryTarget && !extracting && !pending.length"
      v-bind="summaryTarget" :pages-only="mode==='pages_only'" :revision="summaryRevision"
      :disabled="saving" @saving="saving=$event" @saved="summarySaved" />
    <p v-else-if="summaryTarget && pending.length" class="recount-note">确认更新文件订单后，将自动核对上级合计。覆盖原统计前会显示差异并请您确认。</p>
    <el-table :data="rows" border row-key="id" size="small" max-height="50vh">
      <el-table-column width="50" fixed>
        <template #header><el-checkbox aria-label="全选可提取订单" :disabled="busy || !available.length"
          :model-value="available.length > 0 && selected.length === available.length"
          :indeterminate="selected.length > 0 && selected.length < available.length"
          @change="selectAll" /></template>
        <template #default="{row}"><el-checkbox v-model="row.checked" :disabled="busy || !!row.blocked || row.saved"
          :aria-label="'选择 ' + row.number" @change="saveResult=null" /></template>
      </el-table-column>
      <el-table-column label="订单号 / 原文路径" min-width="240">
        <template #default="{row}"><b>{{ row.number }}</b><div>{{ row.path || row.name || '未登记路径' }}</div></template>
      </el-table-column>
      <el-table-column label="提取结果" min-width="185">
        <template #default="{row}">
          <span :class="{problem:row.error}">{{ row.blocked || row.error || (row.values && !row.saved ? hasChanges(row) ? '待核对' : '无变化' : row.status || '待提取') }}</span>
          <div v-if="row.warning" class="problem" role="alert">{{ row.warning }}</div>
          <div v-if="row.categoryOnly" class="problem">未取得完整统计，保留原工作量，仅核对分类</div>
          <details v-if="row.results?.length" :open="row.results.length===1"><summary>{{ row.results.length }} 个文件</summary>
            <div v-for="(file,index) in row.results" :key="index">{{ file.name }} · 字数 {{ file.words ?? '—' }} · 页数 {{ file.pages ?? '—' }}
              <div v-if="row.results.length>1 && file.status!=='counted'" class="problem">{{ file.message || '提取失败' }}</div>
              <span v-if="certificate && row.results.length>1 && file.certificate"> · {{ file.certificate.category }}
                <CertificateReviewNotice v-if="!row.recognized || row.proposed?.review"
                  :certificate="extractedCertificate([file]) || file.certificate" />
              </span>
              <EmbeddedImageReport :report="file.embedded_images" />
            </div>
          </details>
          <details v-if="row.ocr"><summary>核对 OCR 文字</summary><pre>{{ row.ocr }}</pre></details>
        </template>
      </el-table-column>
      <el-table-column v-if="certificate" label="文件类型二级" min-width="205">
        <template #default="{row}">
          <template v-if="row.values && !row.saved && mode==='full'">
            <div v-if="changedCertificate(row)">原值 {{ row.certificate?.category || '未填写' }} {{ row.certificate?.variant }}</div>
            <div v-if="!row.recognized" class="problem">{{ row.results?.length>1 ? '未取得统一类型' : '未取得分类' }}，请人工核实</div>
            <CertificateField v-model="row.proposed" :clearable="false" :disabled="busy || !row.checked || !!row.error"
              :entity-type="row.type" :entity-id="row.id" confirm-hint="点击「确认更新」后记录核实。" />
          </template>
          <template v-else>
            {{ row.proposed?.category || '—' }}
            <CertificateReviewNotice :certificate="row.proposed" />
            <BankVariantSelect v-if="row.proposed?.category==='银行流水'" v-model="row.proposed.variant"
              :disabled="busy || !row.checked || row.saved || !!row.blocked" />
          </template>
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
        <el-alert v-if="saveResult" class="recount-result" :type="saveResult.type" :title="saveResult.title"
          :closable="false" show-icon />
        <span v-else class="recount-summary" role="status">已选 {{ selected.length }} 单，待更新 {{ pending.length }} 单{{ progress }}</span>
        <el-button :disabled="saving" @click="closeDialog()">关闭</el-button>
        <el-button v-if="extracting" @click="controller?.abort()">停止提取</el-button>
        <el-button :loading="extracting" :disabled="busy || !selected.length" @click="extract">开始提取</el-button>
        <el-button type="primary" :loading="saving" :disabled="busy || !pending.length" @click="save">确认更新{{ pending.length ? '（'+pending.length+'）' : '' }}</el-button>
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
import { countPathKey, workloadTotals, recallOrders, hasRecountExtension, isFolderSummaryOrder, recountParentNumbers } from '@/utils/translationFileCounts'
import { certificateChange, certificateSelection, extractedCertificate, isCertificateClient, projectCertificate, savedCertificate } from '@/utils/translationCertificate'
import { notifyOrderCertificateSaved } from '@/utils/orderCertificateSync'
import CertificateField from '@/components/common/CertificateField.vue'
import CertificateReviewNotice from '@/components/common/CertificateReviewNotice.vue'
import BankVariantSelect from '@/components/common/BankVariantSelect.vue'
import { documentCountOptions, extractionWarning, folderCountableFile, folderExtractionMetrics } from '@/utils/folderExtraction'
import { normalizeWordCountMatrix } from '@/utils/wordCountMatrix'
import DocumentExtractionOptions from '@/components/common/DocumentExtractionOptions.vue'
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import FolderSummaryRefresh from '@/components/common/FolderSummaryRefresh.vue'

const notice=ref('')
const saveResult=ref(null)
const summaryTarget=ref(null), summaryRevision=ref(0)
function summarySaved(updated){
  for(const item of updated){
    const row=rows.value.find(row=>row.id===item.id)
    if(row)for(const cell of item.cells)row.before[cell.metric]=cell.after
  }
  emit('saved')
}
const emit = defineEmits(['saved'])
const visible=ref(false), rows=ref([]), mode=ref('full'), options=ref({}), certificate=ref(false)
const extracting=ref(false), saving=ref(false), progress=ref(''), files=ref([])
const busy=computed(()=>extracting.value || saving.value)
const available=computed(()=>rows.value.filter(r=>!r.blocked && !r.saved))
const selected=computed(()=>available.value.filter(r=>r.checked))
const changedCertificate=row=>certificate.value && certificateChange(row.certificate,row.proposed,row.projectFileId,row.type==='project')
const hasChanges=row=>changes(row).length>0 || changedCertificate(row)
const pending=computed(()=>selected.value.filter(r=>r.values && !r.error && hasChanges(r)))
const metrics=computed(()=>folderExtractionMetrics(mode.value))
const shared = path => countPathKey(path).startsWith('//')
const desktop = () => window.xinshiDesktop?.inspectSingleTranslationSource
const localRequired=computed(()=>available.value.some(r=>!shared(r.path) && !(available.value.length===1 && desktop() && folderCountableFile.test(r.path))))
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
  saveResult.value=null
  for(const row of available.value) {
    const original=certificateSelection(row.certificate)
    if(original?.category==='银行流水' && row.proposed?.category==='银行流水')original.variant=row.proposed.variant
    Object.assign(row,{status:'',error:'',warning:'',values:null,results:null,ocr:'',proposed:original,recognized:false,categoryOnly:false})
  }
  notice.value='';progress.value=''
}
watch([mode,options],resetPreview,{flush:'sync'})
function selectAll(value){
  saveResult.value=null
  for(const row of available.value)row.checked=value
}
function choose(event){
  files.value=Array.from(event.target.files || [])
  event.target.value=''
  resetPreview()
}
function entry(order, type, file, hasChildren) {
  const path = (file?.storage_path || order.originalStoragePath || order.networkFilePath || '').trim()
  const summary = isFolderSummaryOrder(order,hasChildren)
  const blocked = order.pageSplit?.role ? '已拆页' : summary
    ? '请在下级文件订单提取' : order.wordCountMatrixSource==='suborder_aggregate'
    ? '请在文件订单操作' : path==='同上一级订单' ? '请在上级订单操作' : ''
  const original = summary ? null : type==='project' ? projectCertificate(order,file) : certificateSelection(order.certificate)
  return {id:order.id,type,path,blocked,number:order.subOrderNo || order.orderNo,
    certificate:original, proposed:certificateSelection(original), projectFileId:file?.id, rootId:order.parentProjectId || order.id,
    name:order.subProjectName || order.sourceFileName || order.projectName,
    before:normalizeWordCountMatrix(order.wordCountMatrix).company, checked:!blocked}
}
function suborderEntries(all, orders) {
  const parents = recountParentNumbers(all)
  const targets = new Set(recallOrders(all, orders).map(row=>row.id))
  for (const row of orders) {
    if (parents.has(row.subOrderNo) && (orders.length===1 || isFolderSummaryOrder(row,true))) targets.add(row.id)
  }
  return all.filter(row=>targets.has(row.id)).map(row=>entry(row,'suborder',null,parents.has(row.subOrderNo)))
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
      const root=entry(project,type,group?.[0],children.length>0)
      list=[root]
      if(children.length){
        if(!root.path && !root.blocked)Object.assign(root,{blocked:'未登记母订单原文路径',checked:false})
        list.push(...suborderEntries(children,children))
      }
    }else{
      if(orders.length===1){
        const detail=await getSubOrder(orders[0].id)
        orders=[{...orders[0],...detail}]
        if(project.listProjection || !project.clientShortName)project=await getProject(detail.parentProjectId || project.id)
      }
      const hierarchy=orders.some(row=>!hasRecountExtension(row) || row.folderInfo || row.wordCountMatrixSource==='suborder_aggregate' || row.subOrderCount || row.wordCountSubOrderCount)
      const all=hierarchy ? await getSubOrdersByProject(project.id) : orders
      list=suborderEntries(all,orders)
    }
    if(!list.length)return ElMessage.warning('未找到可重新统计的原文件订单')
    if(version!==generation)return
    certificate.value=isCertificateClient(project)
    summaryTarget.value=type==='suborder' && orders.length===1 ? {type,id:orders[0].id}
      : list.some(row=>row.type==='suborder') ? {type:'project',id:project.id} : null
    saveResult.value=null
    rows.value=list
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
    return path===relative || path.endsWith('/'+relative) || (available.value.length===1 && countPathKey(row.name)===relative)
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
          if(available.value.length===1 && desktop() && folderCountableFile.test(row.path)){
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
        const classified=settings.certificate && extractedCertificate(row.results,row.proposed)
        row.categoryOnly=!!classified && row.results.some(file=>file.status==='needs_ocr' && !file.metadata_only)
        const values=row.categoryOnly ? {} : workloadTotals(row.results,mode.value)
        row.warning=extractionWarning(row.results)
        if(signal.aborted)break
        const current=await getWordCountMatrix(row.type,row.id)
        if(signal.aborted)break
        if(current.page_split || current.source==='suborder_aggregate')throw Error('订单状态已变化，请刷新')
        if(Object.keys(current.simple_requirement_word_count_matrix || {}).length)throw Error('含简单需求追加工作量，请单独核对')
        row.before=normalizeWordCountMatrix(current).company
        row.values=values
        row.recognized=!!classified
        if(classified)row.proposed=classified
        if((mode.value==='pages_only' || row.warning) && certificate.value && row.before.documents!=null)delete row.values.documents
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
  if(busy.value || !pending.value.length)return
  const version=generation
  const targets=pending.value
  saveResult.value=null
  saving.value=true
  let count=0
  try{
    for(const row of targets){
      if(!visible.value || generation!==version)break
      try{
        const data={changes:changes(row),expected_path:row.path,...changedCertificate(row)}
        const saved=await patchWordCountMatrix(row.type,row.id,data)
        if(data.certificate){
          row.splitApplied = !!data.certificate.identity_split
          row.certificate=savedCertificate(data.certificate)
          row.proposed=certificateSelection(row.certificate)
          row.projectFileId=saved?.project_file_id || row.projectFileId
          notifyOrderCertificateSaved(row)
        }
        row.saved=true; row.checked=false
        row.status=row.splitApplied ? '已更新，已按证件类型生成下级子订单' : '已更新'
        count++
        window.dispatchEvent(new CustomEvent('translation-word-count-saved',{detail:{entityType:row.type,entityId:row.id}}))
      }catch(error){row.error=getLocalizedErrorMessage(error,'保存失败，请重新提取')}
    }
    if (!visible.value || generation!==version) return
    const failed=targets.length-count
    const onlyType=targets.filter(row=>row.saved && !row.splitApplied && !changes(row).length).length
    const success=onlyType===count ? '文件类型二级更新成功' : '工作量更新成功'
    saveResult.value = !failed
      ? {type:'success', title:`${success}，已更新 ${count} 单` + (onlyType && onlyType<count ? `，其中 ${onlyType} 单仅更新文件类型二级` : '')}
      : {type:count?'warning':'error', title:`已更新 ${count} 单，失败 ${failed} 单，请查看失败行的提示`}
    if(targets.some(row=>row.splitApplied))saveResult.value.title+='，已按证件类型生成下级子订单'
    if(count){
      summaryRevision.value++
      emit('saved')
    }
  }finally{saving.value=false}
}
defineExpose({open})
</script>

<style scoped>
:global(.el-dialog.recount-orders){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
:global(.recount-orders .el-dialog__body){flex:1;min-height:0;overflow:auto}
:global(.recount-orders .el-dialog__footer),:global(.recount-orders .el-dialog__header){flex:none}
.recount-footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:8px}
.recount-summary{margin-right:auto}
.recount-result{flex:1 1 310px;text-align:left}
.recount-result :deep(.el-alert__title){font-size:15px;font-weight:600}
.recount-note{font-size:13px;line-height:1.5}
.changed{color:var(--el-color-primary)}
.problem{color:#c62828}
pre{max-height:130px;overflow:auto;white-space:pre-wrap}
</style>
