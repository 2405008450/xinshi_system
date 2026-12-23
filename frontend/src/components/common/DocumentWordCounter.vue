<template>
  <section class="document-counter" :class="{ 'is-compact': compact }" data-dialog-field-search-label="文件字数统计">
    <div v-if="!compact" class="counter-heading">
      <strong>从文件统计工作量</strong>
      <span>{{ certificate ? "A 模式按证件规则判定份数。" : "每个成功提取的文件计 1 份。" }}回填其他口径时自动补入空白份数，保留已填份数。</span>
    </div>
    <div class="counter-toolbar">
      <el-radio-group v-model="source" :disabled="busy" size="small">
        <el-radio-button value="upload">选择本机文件</el-radio-button>
        <el-radio-button value="unc">UNC 共享路径</el-radio-button>
      </el-radio-group>
      <el-tooltip placement="bottom-end">
        <template #content>
          <div class="counter-rules-tooltip">
            <div>{{ certificate ? 'A 模式按证件规则判定份数；' : '每个成功提取的文件计 1 份；' }}回填其他口径时自动补入空白份数，保留已填份数。</div>
            <div>支持 Office、WPS（.wps/.et/.dps）、PDF、TXT 及图片；每批最多 50 份，单文件 50 MB，合计 200 MB。</div>
            <div>Excel/ET 页数只计可见工作表，隐藏内容只影响字数；PPT/DPS 页数为幻灯片数量。</div>
            <div>内嵌图片选项适用于 Word 和 PDF，扫描件仍按原规则自动识别。</div>
          </div>
        </template>
        <span class="counter-rules-tip">规则说明</span>
      </el-tooltip>
    </div>
    <DocumentExtractionOptions v-model="mode" v-model:count-options="countOptions" :disabled="busy" :compact="compact" />
    <small v-if="pagesOnly" class="counter-inline-hint">B 模式不提取正文、不运行 OCR，无法取得页数时留空。</small>
    <p v-if="showOriginalPath" class="counter-path" :title="originalPath">当前原文路径：{{ originalPath }}</p>
    <div v-if="source === 'upload'" class="counter-input">
      <div class="counter-upload-row">
        <input ref="fileInput" type="file" multiple accept=".docx,.xlsx,.pptx,.doc,.xls,.ppt,.wps,.et,.dps,.pdf,.txt,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.webp" :disabled="busy" aria-label="选择待统计文件" @change="pickFiles" />
        <label class="counter-folder-picker">本机文件夹<input ref="folderInput" type="file" multiple webkitdirectory :disabled="busy" aria-label="选择重新统计文件夹" @change="pickFiles" /></label>
      </div>
      <div class="counter-actions-bar">
        <small class="counter-inline-hint">
          <template v-if="originalPath">需重新选择对应文件或文件夹以读取本机原文。</template>
          <template v-else-if="hasRun || hasCounts">重新提取将统计所选的全部本机文件。</template>
          <template v-else>A 模式下图片和扫描 PDF 将自动使用 OCR。</template>
        </small>
        <div class="counter-options">
          <el-button size="small" type="primary" :disabled="busy || !canStart" :loading="busy" @click="start(false)">开始统计</el-button>
          <el-button v-if="hasRun || hasCounts || folderPicked" size="small" :disabled="busy || !canRecount" @click="start(true)">重新提取工作量</el-button>
          <el-button v-if="busy" size="small" type="danger" plain :loading="cancelling" @click="cancel">取消统计</el-button>
        </div>
      </div>
    </div>
    <div v-else class="counter-input">
      <el-input v-model="path" size="small" :disabled="busy" placeholder="例如 \\Win-server\共享目录\项目文件" aria-label="统计共享路径" @input="clearDiscovery" />
      <div class="counter-actions-bar">
        <div class="counter-unc-controls">
          <el-checkbox v-model="recursive" :disabled="busy" @change="clearDiscovery">包含子文件夹</el-checkbox>
          <el-button size="small" :loading="discovering" :disabled="busy || !path.trim()" @click="discover">读取文件列表</el-button>
        </div>
        <div class="counter-options">
          <el-button size="small" type="primary" :disabled="busy || !canStart" :loading="busy" @click="start(false)">开始统计</el-button>
          <el-button v-if="hasRun || hasCounts || folderPicked" size="small" :disabled="busy || !canRecount" @click="start(true)">重新提取工作量</el-button>
          <el-button v-if="busy" size="small" type="danger" plain :loading="cancelling" @click="cancel">取消统计</el-button>
        </div>
      </div>
      <small v-if="directShared && !available.length" class="counter-inline-hint">直接点击“开始统计”读取该路径（含子文件夹），也可先读取列表勾选指定文件。</small>
      <el-table v-if="available.length" :data="available" max-height="180" size="small" row-key="relative_path" @selection-change="value => selected = value">
        <el-table-column type="selection" :selectable="() => !busy" width="40" /><el-table-column prop="relative_path" label="选择需要统计的共享文件" min-width="220" show-overflow-tooltip /><el-table-column label="大小" width="90"><template #default="{row}">{{ Math.ceil(row.size/1024) }} KB</template></el-table-column>
      </el-table>
      <small v-if="available.length" class="counter-inline-hint">共 {{ available.length }} 份，已选 {{ selected.length }} 份。仅处理勾选的文件。</small>
      <small v-else-if="(hasRun || hasCounts) && !directShared" class="counter-inline-hint">重新提取将读取当前共享路径下的全部文件。</small>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-alert v-else-if="notice" :title="notice" type="info" :closable="false" />
    <el-progress v-if="busy && result" :percentage="Math.round(result.completed/Math.max(1,result.total)*100)" />
    <template v-if="result">
      <div class="counter-summary">{{ result.completed }} / {{ result.total }} 份已处理 · 成功 {{ result.counted_files }} 份 · 待处理／失败 {{ result.failed_files }} 份</div>
      <small v-if="certificate && result.files.length > 1 && (currentCertificate?.category === '银行流水' || result.files.some(file => file.certificate?.category === '银行流水'))">
        合计回填按一个订单计价，版本不同请分成子订单选择。
      </small>
      <div class="counter-metrics"><div v-for="item in metrics" :key="item.key" class="counter-metric"><span>{{ item.label }}</span><strong>{{ formatMetric(result[item.key]) }}</strong></div></div>
      <el-alert v-if="hasOcr" :title="`本次包含机器识别结果，请展开文件行核对识别文本后回填。实际引擎：${ocrEngineNames}。`" type="warning" :closable="false" />
      <el-table :data="result.files" max-height="260" size="small">
        <el-table-column v-if="!pagesOnly" type="expand" width="35">
          <template #default="{row}"><div class="ocr-preview"><strong>识别文本</strong><el-input v-if="row.ocr_text" :model-value="row.ocr_text" type="textarea" :rows="8" readonly aria-label="OCR识别文本" /><span v-else>该文件未使用 OCR。</span></div></template>
        </el-table-column>
        <el-table-column prop="name" label="文件" min-width="200" show-overflow-tooltip />
        <el-table-column v-if="(certificate && !pagesOnly) || canSelectBankVariant" label="文件类型二级" min-width="188">
          <template #default="{row}">
            {{ canSelectBankVariant ? '银行流水' : row.certificate?.category || '—' }}
            <CertificateReviewNotice :certificate="previewCertificate(row)" />
            <BankVariantSelect v-if="canSelectBankVariant" :model-value="displayCertificate.variant" :append-to="dimensionTarget"
              @visible-change="syncDimensionTarget" @update:model-value="setBankVariant" />
          </template>
        </el-table-column>
        <el-table-column v-if="result.files.some(row => row.embedded_images)" label="内嵌图片" min-width="250">
          <template #default="{row}"><EmbeddedImageReport :report="row.embedded_images" /></template>
        </el-table-column>
        <el-table-column v-for="item in metrics" :key="item.key" :label="item.label" :min-width="item.key === 'cjk_chars_korean_words' ? 175 : 115">
          <template #default="{row}">{{ formatMetric(row[item.key]) }}</template>
        </el-table-column>
        <el-table-column label="状态／说明" min-width="160">
          <template #default="{row}">{{ row.status !== 'counted' ? row.message : row.ocr_used ? 'OCR 完成，待复核' : row.page_note || '完成' }}</template>
        </el-table-column>
      </el-table>
      <el-checkbox v-if="hasOcr" v-model="ocrConfirmed">已核对 OCR 识别文本，允许回填统计结果</el-checkbox>
      <div v-if="pendingAction" class="counter-path-choice" role="group" aria-label="核对原文路径">
        <strong>{{ selectedSource.manual ? '请核对本次选择的原文' : '本次统计来源与原文路径不同' }}</strong>
        <div class="counter-path">当前原文路径　{{ originalPath || '未登记' }}</div>
        <div v-if="selectedSource.path || selectedSource.name" class="counter-path">本次统计来源　{{ selectedSource.path || selectedSource.name }}</div>
        <small v-if="syncBlocked">{{ syncBlocked }}</small>
        <template v-else>
          <template v-if="selectedSource.manual">
            <small>浏览器无法核实完整路径。如需同步，请粘贴所选文件或文件夹的完整路径。</small>
            <el-input v-model="manualPath" aria-label="本次统计的完整原文路径" placeholder="例如 D:\原文\成绩单.pdf" />
            <small v-if="manualPath && !syncPath" class="counter-path-error">请检查绝对路径，末尾名称须与本次选择一致。</small>
          </template>
          <small>是否同步更新原文路径？回填后需保存。保留原路径时，下次按订单重新提取仍使用原路径。</small>
        </template>
        <small v-if="preserveMetadata && certificate">仅回填统计时，保留已登记的文件类型二级和流水版本。</small>
        <div class="counter-apply">
          <el-button @click="pendingAction=''">取消</el-button>
          <el-button @click="resolveSource(false)">{{ preserveMetadata || !originalPath ? '仅回填统计' : '保留原路径并回填' }}</el-button>
          <el-button v-if="!syncBlocked" type="primary" :disabled="!syncPath" @click="resolveSource(true)">同步路径并回填</el-button>
        </div>
      </div>
      <template v-if="splitCertificate && !pendingAction">
        <IdentitySplitNotice v-if="identitySplit(currentCertificate)?.job_id !== identitySplit(splitCertificate)?.job_id"
          :certificate="splitCertificate" />
        <div class="counter-apply">
          <el-button type="primary" :disabled="hasOcr && !ocrConfirmed" @click="requestApply('replace')">
            {{ hasCounts ? '确认覆盖我司工作量并带入拆页' : '回填我司工作量并带入拆页' }}
          </el-button>
          <small>回填整份文件的页数、字数等统计，保存订单或工作量后生成子订单。</small>
        </div>
      </template>
      <div v-else-if="result.recount && !pendingAction" class="counter-apply">
        <el-button type="primary" :disabled="(!result.warning && (!!result.failed_files || !result.counted_files)) || (hasOcr && !ocrConfirmed)"
          @click="requestApply('replace')">确认覆盖我司工作量</el-button>
        <small>仅覆盖本次取得的统计项，保留其他数值。也可在下方单独回填。</small>
      </div>
      <div v-if="result.status === 'completed' && !splitCertificate" v-show="!pendingAction" ref="applyPanel" class="counter-apply">
        <el-select v-model="dimension" aria-label="统计结果回填维度" style="width:140px"
          :append-to="dimensionTarget" @visible-change="syncDimensionTarget">
          <el-option label="预统计" value="preliminary" />
          <el-option label="我司统计" value="company" />
        </el-select>
        <select v-model="metric" aria-label="统计结果回填口径" class="counter-metric-select"><option v-for="item in metrics" :key="item.key" :value="item.key">{{ item.label }}</option></select>
        <el-button :disabled="!canApply" @click="apply">回填统计结果</el-button>
        <small v-if="result.warning" role="alert">{{ result.warning }}</small>
        <small v-else-if="result.failed_files">存在未成功统计的文件，请处理后重新统计，避免回填不完整总量。</small>
        <small v-else-if="metric === 'pages' && result.pages == null">部分文件无法取得页数，可选择“份数”回填，页数请手动核对。</small>
      </div>
      <div v-if="replacing" class="counter-apply"><el-alert title="该字段已有统计。确认后只替换所选字段，其他统计保留。回填后仍需保存。" type="warning" :closable="false" /><el-button @click="replacing=false">取消替换</el-button><el-button type="primary" @click="requestApply('metric')">确认替换统计</el-button></div>
    </template>
  </section>
</template>
<script setup>
import {computed, nextTick, onBeforeUnmount, ref, watch} from 'vue'
import api from '@/api'
import {recountFiles,cancelDocumentCount, uploadDocumentCount, verifySharedSelection} from '@/api/documentWordCounts'
import {workloadTotals} from '@/utils/translationFileCounts'
import {localWorkloadSource, matchingWorkloadPath, sameWorkloadPath, sharedWorkloadSource, workloadPath} from '@/utils/workloadSourcePath'
import {extractedCertificate, identitySplit} from '@/utils/translationCertificate'
import IdentitySplitNotice from './IdentitySplitNotice.vue'
import {documentCountOptions, extractedDocuments, extractionWarning} from '@/utils/folderExtraction'
import EmbeddedImageReport from './EmbeddedImageReport.vue'
import DocumentExtractionOptions from './DocumentExtractionOptions.vue'
import BankVariantSelect from './BankVariantSelect.vue'
import CertificateReviewNotice from './CertificateReviewNotice.vue'
import {FILE_WORD_COUNT_METRICS} from '@/utils/wordCountMatrix'
const emit = defineEmits(['apply', 'file-name', 'certificate', 'bank-variant', 'update:sourcePath', 'clear-split'])
const props = defineProps({
  compact: Boolean,
  certificate:Boolean, currentCertificate:Object, currentMatrix: {type:Object, default:()=>({})},
  sourcePath:String, registeredPath:String, canSyncSourcePath:Boolean,
})
const source=ref('upload'), path=ref(''), recursive=ref(true), files=ref([]), available=ref([]), selected=ref([])
const fileInput=ref(null), folderInput=ref(null)
const inputPath=computed(()=>workloadPath(props.sourcePath))
const originalPath=computed(()=>workloadPath(props.registeredPath ?? props.sourcePath))
const showOriginalPath=computed(()=>!!originalPath.value && (source.value!=='unc' || !sameWorkloadPath(originalPath.value,path.value)))
const pendingAction=ref(''), manualPath=ref(''), accepted=ref(false), pendingVariant=ref(), statisticsOnly=ref(false)
const selectedSource=computed(()=>source.value==='upload'
  ? localWorkloadSource(files.value)
  : sharedWorkloadSource(path.value,selected.value,available.value,recursive.value,result.value?.wholePath,originalPath.value))
const needsConfirmation=computed(()=>props.sourcePath!==undefined && (originalPath.value || props.canSyncSourcePath)
  && !accepted.value && (!selectedSource.value.path || !sameWorkloadPath(originalPath.value,selectedSource.value.path)))
const syncBlocked=computed(()=>!props.canSyncSourcePath || originalPath.value==='同上一级订单'
  ? '此处不能修改原文路径，仅可回填统计。' : selectedSource.value.reason)
const syncPath=computed(()=>selectedSource.value.manual
  ? matchingWorkloadPath(manualPath.value,selectedSource.value.name) : selectedSource.value.path)
const preserveMetadata=computed(()=>!!originalPath.value && (!selectedSource.value.manual
  || !sameWorkloadPath(selectedSource.value.name,originalPath.value.split('\\').at(-1))
  || (!!manualPath.value && !sameWorkloadPath(syncPath.value,originalPath.value))))
const mode = ref('full')
const countOptions = ref({})
const pagesOnly = computed(() => mode.value === 'pages_only')
const metrics = computed(() => pagesOnly.value
  ? FILE_WORD_COUNT_METRICS.filter(item => ['documents', 'pages'].includes(item.key))
  : FILE_WORD_COUNT_METRICS)
const busy=ref(false), cancelling=ref(false), discovering=ref(false), error=ref(''), notice=ref(''), result=ref(null)
const currentJobId=ref('')
const splitCertificate=computed(()=>{
  const data=result.value
  if(!props.certificate || pagesOnly.value || data?.status!=='completed' || data.files?.length!==1)return null
  const file=data.files[0]
  return file.status==='counted' && identitySplit(file.certificate) ? file.certificate : null
})
// 统计工具仅能把单个文件的分类带到当前订单。多文件合计不替各文件指定同一版本。
const displayCertificate=computed(()=>needsConfirmation.value && !pagesOnly.value
  ? {...result.value?.files?.[0]?.certificate,variant:pendingVariant.value} : props.currentCertificate)
function previewCertificate(file) {
  // 单文件已回填时跟随表单上的核实操作，其余文件独立展示本次识别依据。
  const current=displayCertificate.value
  if (splitCertificate.value && identitySplit(current)?.job_id !== identitySplit(file.certificate)?.job_id) return file.certificate
  if (result.value?.files?.length===1 && !needsConfirmation.value && !statisticsOnly.value &&
      current && (pagesOnly.value || current.category===file.certificate?.category)) return current
  return extractedCertificate([file]) || file.certificate
}
function setBankVariant(variant) {
  if(needsConfirmation.value)pendingVariant.value=variant
  else emit('bank-variant',variant)
}
const canSelectBankVariant=computed(()=>!statisticsOnly.value && displayCertificate.value?.category==='银行流水'
  && result.value?.status==='completed' && result.value.files?.length===1
  && ['counted','needs_ocr'].includes(result.value.files[0].status))
const ocrConfirmed=ref(false)
const ocrEngineNames=computed(()=>[...new Set((result.value?.files || []).filter(file=>file.ocr_used).map(file=>file.ocr_engine || '本地 OCR'))].join('、'))
const hasOcr=computed(()=>!pagesOnly.value && result.value?.files?.some(file=>file.ocr_used))
const dimension=ref('preliminary'), metric=ref('words'), replacing=ref(false)
const applyPanel = ref(null), dimensionTarget = ref()
function syncDimensionTarget(visible) {
  // 把选项放在工作量浮窗内，切换回填维度时不能触发点击外部关闭。
  if (visible) dimensionTarget.value = applyPanel.value?.closest('.el-popover') || undefined
}
let timer, active=true, runToken=0, requestController=null
const directShared=computed(()=>props.sourcePath!==undefined && source.value==='unc' && path.value.trim() && recursive.value && !available.value.length)
const canStart=computed(()=>!discovering.value && (source.value==='upload' ? files.value.length>0 : directShared.value || selected.value.length>0))
const canRecount=computed(()=>!discovering.value && (source.value==='upload' ? files.value.length>0
  : !!path.value.trim() && (!available.value.length || selected.value.length>0)))
function clearDiscovery(){available.value=[];selected.value=[]}
function pickFiles(event){
  const other=event.target===fileInput.value ? folderInput.value : fileInput.value
  if(other)other.value=''
  files.value=Array.from(event.target.files || [])
}
let syncingPath='', pendingFilename=''
watch(source,()=>{
  // 切换来源会销毁浏览器文件输入框，不能继续读取已不显示的上一次选择。
  files.value=[]
  clearDiscovery()
})
watch(inputPath,(value,previous)=>{
  if(syncingPath && sameWorkloadPath(value,syncingPath)){
    // 从共享目录中单选文件并同步后，下次重提应读取这个文件。
    if(source.value==='unc' && !sameWorkloadPath(path.value,value)){
      path.value=value
      clearDiscovery()
    }
    return
  }
  if(previous!==undefined && sameWorkloadPath(value,previous))return
  if(busy.value){
    runToken++
    clearTimeout(timer)
    requestController?.abort()
    if(currentJobId.value)cancelDocumentCount(currentJobId.value).catch(()=>{})
    busy.value=false
  }
  path.value=value.startsWith('\\\\') ? value : ''
  source.value=path.value ? 'unc' : 'upload'
  if(fileInput.value)fileInput.value.value=''
  if(folderInput.value)folderInput.value.value=''
  files.value=[]
  clearDiscovery()
},{immediate:true})
function isAbortError(exc){return exc?.code==='ERR_CANCELED' || exc?.name==='CanceledError' || exc?.name==='AbortError'}
function detail(exc){return exc?.detail || exc?.response?.data?.detail || exc?.message || '统计失败，请重试'}
async function discover(){
  path.value=workloadPath(path.value)
  discovering.value=true;error.value='';notice.value='';clearDiscovery();const requestedPath=path.value, requestedRecursive=recursive.value
  try{
    const data=await api.post('/document-word-count/discover',{path:requestedPath,recursive:requestedRecursive},{timeout:60000})
    if(source.value!=='unc' || path.value!==requestedPath || recursive.value!==requestedRecursive)return
    available.value=data.files
    if(!data.files.length)error.value='未找到支持的文件，请检查目录或访问权限'
  }catch(exc){
    if(source.value==='unc' && path.value===requestedPath)error.value=detail(exc)
  }finally{discovering.value=false}
}
const hasRun=ref(false)
const folderPicked=computed(()=>source.value==='upload' && !!files.value[0]?.webkitRelativePath)
const hasCounts=computed(()=>['company','preliminary'].some(key=>Object.values(props.currentMatrix?.[key] || {}).some(value=>value!=null)))
function replaceWorkload(){
  const values=workloadTotals(result.value.files,mode.value)
  if(splitCertificate.value && !statisticsOnly.value){
    if(hasOcr.value && !ocrConfirmed.value)return
    fillCertificate(result.value,fileSourceKey(result.value.files[0].name),true)
  } else if (!result.value.warning && identitySplit(props.currentCertificate)) emit('clear-split')
  if(props.certificate && (pagesOnly.value || result.value.warning) && props.currentMatrix?.company?.documents!=null)delete values.documents
  emit('apply',{dimension:'company',values})
  replacing.value=false
  notice.value='已回填我司工作量，请保存。'
}
watch([source,path,files],()=>{hasRun.value=false})
function fileSourceKey(name){
  const file=files.value[0]
  return source.value==='upload'
    ? JSON.stringify(['upload',file.webkitRelativePath || file.name,file.size,file.lastModified])
    : JSON.stringify(['unc',path.value,name])
}
function fillCertificate(data, sourceKey, applySplit=false){
  if (needsConfirmation.value || !props.certificate || pagesOnly.value || data.status!=='completed' || data.files?.length!==1)return
  const [file]=data.files
  const classification=extractedCertificate(data.files)
  if(!classification || (identitySplit(classification) && !applySplit))return
  if(file.status==='counted')classification.documents=extractedDocuments(file)
  emit('certificate',classification,sourceKey)
}
function resetDecision(){
  accepted.value=false
  statisticsOnly.value=false
  pendingAction.value=''
  manualPath.value=''
  pendingFilename=''
  pendingVariant.value=undefined
}
function offerFilename(name){
  const filename=name.split(/[\\/]/).pop()
  if(needsConfirmation.value)pendingFilename=filename
  else emit('file-name',filename)
}
async function start(refresh=false){
  if(busy.value || !(refresh ? canRecount.value : canStart.value))return
  resetDecision()
  if(source.value==='unc')path.value=workloadPath(path.value)
  const selection=source.value==='unc' && available.value.length ? [...selected.value] : undefined
  if(refresh || folderPicked.value || directShared.value){
    const token=++runToken
    requestController=new AbortController()
    currentJobId.value=''
    busy.value=true;result.value=null;error.value='';notice.value='';ocrConfirmed.value=false;replacing.value=false
    try{
      const filesRead=await recountFiles(path.value,source.value==='upload'?files.value:null,
        requestController.signal,documentCountOptions(mode.value,countOptions.value,props.certificate),selection)
      if(!active || token!==runToken)return
      const success=filesRead.filter(file=>file.status==='counted')
      result.value=normalizeCountResult({recount:true,wholePath:source.value==='unc' && !selection,files:filesRead,total:filesRead.length,completed:filesRead.length,
        counted_files:success.length,failed_files:filesRead.length-success.length,status:'completed',
        documents:success.reduce((sum,file)=>sum+extractedDocuments(file),0)})
      if(filesRead.length===1){
        if(!refresh && directShared.value && !hasRun.value && success.length)offerFilename(filesRead[0].name)
        fillCertificate(result.value,fileSourceKey(filesRead[0].name))
      }
      hasRun.value=true
      notice.value=selection ? `已统计勾选的 ${filesRead.length} 个文件，核对后回填工作量。` : '已统计全部 '+filesRead.length+' 个文件，核对后回填工作量。'
    }catch(exc){if(active && token===runToken && !isAbortError(exc))error.value=detail(exc)}
    finally{if(active && token===runToken)busy.value=false}
    return
  }
  if((source.value==='upload'?files.value.length:selected.value.length)>50){error.value='每批最多选择 50 份文件';return}
  clearTimeout(timer)
  requestController?.abort()
  const token=++runToken
  requestController=new AbortController()
  busy.value=true;cancelling.value=false;error.value='';notice.value='';result.value=null;ocrConfirmed.value=false;replacing.value=false;currentJobId.value=''
  try{
    const options = documentCountOptions(mode.value, countOptions.value, props.certificate)
    const names = source.value === 'upload' ? files.value.map(file => file.name) : selection.map(file => file.relative_path)
    let response
    if(source.value==='upload'){
      response = await uploadDocumentCount(files.value, requestController.signal, options)
    }else response=await api.post('/document-word-count/paths',{path:path.value,relative_paths:names,...options},{timeout:60000,signal:requestController.signal})
    if(!active || token!==runToken)return
    if (!hasRun.value && names.length === 1)offerFilename(names[0])
    currentJobId.value=response.job_id
    await poll(response.job_id, token, fileSourceKey(names[0]),selection)
  }catch(exc){
    if(!active || token!==runToken || isAbortError(exc))return
    error.value=detail(exc);busy.value=false;currentJobId.value=''
  }
}
async function cancel(){
  if(!busy.value || cancelling.value)return
  cancelling.value=true
  clearTimeout(timer)
  runToken++
  requestController?.abort()
  requestController=null
  const jobId=currentJobId.value
  currentJobId.value=''
  try{
    if(jobId){
      const data=await cancelDocumentCount(jobId)
      if(active && data)result.value=normalizeCountResult({...data, status:'cancelled'})
    }else if(result.value){
      result.value={...result.value,status:'cancelled'}
    }
  }catch(_){
    if(active && result.value)result.value={...result.value,status:'cancelled'}
  }finally{
    if(active){
      busy.value=false
      cancelling.value=false
      error.value=''
      notice.value='已取消本次工作量统计，可重新选择文件或再次开始。'
    }
  }
}
function normalizeCountResult(data) {
  const files = (data.files || []).map(file => ({...file, documents: extractedDocuments(file)}))
  const counted = files.filter(file => file.status === 'counted')
  // 旧服务可能只有成功文件数和文件明细，无法识别的页数等指标保持为空。
  const totals = {...data, files, documents: data.documents ?? data.counted_files ?? counted.length}
  if (data.status === 'completed' && files.some(file => file.metadata_only) &&
      files.every(file => file.status === 'counted' || file.metadata_only)) {
    const values = workloadTotals(files, mode.value)
    for (const {key} of metrics.value) totals[key] = values[key] ?? null
    totals.warning = extractionWarning(files)
    return totals
  }
  for (const {key} of metrics.value) {
    if (totals[key] == null) {
      totals[key] = counted.length && counted.every(file => Number.isSafeInteger(file[key]))
        ? counted.reduce((total, file) => total + file[key], 0) : null
    }
  }
  return totals
}
async function poll(id, token, sourceKey, selection){
  if(!active || token!==runToken)return
  try{
    const data=await api.get(`/document-word-count/jobs/${id}`,{signal:requestController?.signal})
    if(!active || token!==runToken)return
    if(selection && data.status==='completed'){
      result.value=null
      verifySharedSelection(selection,data.files,data.total)
    }
    result.value=normalizeCountResult(data)
    if(['completed','failed','cancelled'].includes(data.status)){
      busy.value=false;currentJobId.value=''
      if(data.status==='completed')hasRun.value=true
      fillCertificate(data,sourceKey)
      if(data.status==='failed')error.value='任务中断，请重新统计'
      if(data.status==='cancelled')notice.value='已取消本次工作量统计，可重新选择文件或再次开始。'
      return
    }
    timer=setTimeout(()=>poll(id, token, sourceKey,selection),800)
  }catch(exc){
    if(!active || token!==runToken || isAbortError(exc))return
    error.value=detail(exc);busy.value=false;currentJobId.value=''
  }
}
function formatMetric(value){return Number.isSafeInteger(value) ? value.toLocaleString('zh-CN') : '—'}
const canApply=computed(()=>result.value?.status==='completed' && (result.value.warning || (result.value.counted_files>0 && result.value.failed_files===0)) && (!hasOcr.value || ocrConfirmed.value) && Number.isSafeInteger(result.value[metric.value]) && result.value[metric.value]>=0)
function apply(){
  if(!canApply.value)return
  const current=props.currentMatrix?.[dimension.value] || {}
  if(current[metric.value]!=null){replacing.value=true;return}
  requestApply('metric')
}
function requestApply(action){
  replacing.value=false
  if(needsConfirmation.value){pendingAction.value=action;return}
  if(action==='replace')return replaceWorkload()
  if(!canApply.value)return
  if(dimension.value==='company' && identitySplit(props.currentCertificate))emit('clear-split')
  emit('apply',{dimension:dimension.value,metric:metric.value,value:result.value[metric.value],documents:result.value.documents})
}
async function resolveSource(sync){
  const action=pendingAction.value, data=result.value
  if(!action || !data || (hasOcr.value && !ocrConfirmed.value))return
  if(sync && (syncBlocked.value || !syncPath.value))return
  const fillName=pendingFilename && (sync || !originalPath.value)
  statisticsOnly.value=!sync && preserveMetadata.value
  accepted.value=true
  pendingAction.value=''
  // 路径变化时外层会清除旧的证件分类。等路径更新完成后再回填新文件的类型、份数和工作量。
  if(sync && !sameWorkloadPath(originalPath.value,syncPath.value)){
    syncingPath=syncPath.value
    emit('update:sourcePath',syncingPath)
    await nextTick()
    syncingPath=''
  }
  if(!active || result.value!==data)return
  if(fillName)emit('file-name',pendingFilename)
  if(!statisticsOnly.value && data.files.length===1)fillCertificate(data,fileSourceKey(data.files[0].name))
  await nextTick()
  if(!active || result.value!==data)return
  if(!statisticsOnly.value && pendingVariant.value!==undefined)emit('bank-variant',pendingVariant.value)
  requestApply(action)
  notice.value=sync ? '已回填原文路径和统计结果，请保存。' : '已回填统计结果，原文路径保持不变，请保存。'
}
watch([dimension,metric,ocrConfirmed],()=>{replacing.value=false;pendingAction.value=''})
watch(()=>result.value?.completed,()=>{ocrConfirmed.value=false})
watch(mode, () => { metric.value = pagesOnly.value ? 'pages' : 'words' })
watch([source,path,recursive,mode,countOptions,files,selected],()=>{
  if(busy.value || syncingPath)return
  resetDecision()
  result.value=null
  error.value=''
  notice.value=''
  replacing.value=false
  ocrConfirmed.value=false
})
onBeforeUnmount(()=>{
  active=false
  clearTimeout(timer)
  requestController?.abort()
  if(busy.value && currentJobId.value)cancelDocumentCount(currentJobId.value).catch(()=>{})
})
</script>
<style scoped>
.document-counter{border:1px solid var(--el-border-color);border-radius:6px;padding:10px 12px;margin:10px 0;background:var(--el-bg-color);display:flex;flex-direction:column;gap:6px}
.document-counter.is-compact{border:0;border-radius:0;padding:0;margin:0;background:transparent}
.counter-heading{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.counter-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.counter-rules-tip{font-size:12px;color:var(--el-text-color-secondary);border-bottom:1px dashed var(--el-border-color-dark);cursor:help}
.counter-rules-tooltip{max-width:340px;line-height:1.55;display:grid;gap:4px}
.counter-path{margin:0;font-size:12px;color:var(--el-text-color-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.counter-inline-hint{font-size:12px;color:var(--el-text-color-secondary);line-height:1.4}
.counter-path-choice{border:1px solid var(--el-color-warning-light-5);padding:10px;border-radius:6px;margin-top:4px}
.counter-path-choice .counter-path{white-space:normal;overflow-wrap:anywhere;margin:4px 0}
.counter-path-choice small{display:block;margin:4px 0}
.counter-path-choice .counter-path-error{color:var(--el-color-danger)}
.counter-options,.counter-apply{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.counter-heading span,.document-counter small{font-size:12px;color:var(--el-text-color-secondary)}
.counter-input{display:grid;gap:6px}
.counter-upload-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:12px}
.counter-folder-picker{display:inline-flex;align-items:center;gap:6px;color:var(--el-text-color-regular)}
.counter-actions-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.counter-unc-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.counter-summary{padding:4px 0;font-size:12px;color:var(--el-text-color-regular)}
.counter-apply{padding-top:4px}
.counter-metric-select{width:220px;max-width:100%;height:30px;border:1px solid var(--el-border-color);border-radius:4px;padding:0 8px;background:var(--el-bg-color);color:var(--el-text-color-regular);font:inherit;font-size:12px;cursor:pointer}
.counter-metric-select:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:1px}
.ocr-preview{padding:10px;display:grid;gap:6px}
.counter-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px}
.counter-metric{display:flex;flex-direction:column;gap:4px;padding:8px;background:var(--el-fill-color-light);border:1px solid var(--el-border-color-lighter);border-radius:6px}
.counter-metric span{font-size:12px;color:var(--el-text-color-secondary)}
.counter-metric strong{font-size:16px;color:var(--el-text-color-primary)}
</style>
