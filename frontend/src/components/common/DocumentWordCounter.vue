<template>
  <section class="document-counter" data-dialog-field-search-label="文件字数统计">
    <div class="counter-heading"><strong>从文件统计工作量</strong><span>{{ certificate ? "A 模式按证件规则判定份数。" : "每个成功提取的文件计 1 份。" }}回填其他口径时自动补入空白份数，保留已填份数。</span></div>
    <DocumentExtractionOptions v-model="mode" v-model:count-options="countOptions" :disabled="busy" />
    <small v-if="pagesOnly">B 模式不提取正文、不运行 OCR。无法取得页数时留空。</small>
    <el-radio-group v-model="source" :disabled="busy" size="small"><el-radio-button value="upload">选择本机文件</el-radio-button><el-radio-button value="unc">UNC 共享路径</el-radio-button></el-radio-group>
    <div v-if="source === 'upload'" class="counter-input">
      <input ref="fileInput" type="file" multiple accept=".docx,.xlsx,.pptx,.doc,.xls,.ppt,.wps,.et,.dps,.pdf,.txt,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.webp" :disabled="busy" aria-label="选择待统计文件" @change="pickFiles" />
      <label>本机文件夹<input type="file" multiple webkitdirectory :disabled="busy" aria-label="选择重新统计文件夹" @change="pickFiles" /></label>
      <small v-if="hasRun || hasCounts">重新提取将统计所选的全部本机文件。</small>
      <small>支持 Office、WPS（.wps／.et／.dps）、PDF、TXT 及图片。WPS 专有格式需可用转换组件。A 模式下图片和扫描 PDF 使用 OCR。每批最多 50 份，单文件 50 MB，合计 200 MB。</small>
    </div>
    <div v-else class="counter-input">
      <el-input v-model="path" :disabled="busy" placeholder="例如 \\Win-server\共享目录\项目文件" aria-label="统计共享路径" @input="clearDiscovery" />
      <div><el-checkbox v-model="recursive" :disabled="busy" @change="clearDiscovery">包含子文件夹</el-checkbox><el-button :loading="discovering" :disabled="busy || !path.trim()" @click="discover">读取文件列表</el-button></div>
      <el-table v-if="available.length" :data="available" max-height="210" size="small" row-key="relative_path" @selection-change="value => selected = value">
        <el-table-column type="selection" width="40" /><el-table-column prop="relative_path" label="选择需要统计的共享文件" min-width="220" show-overflow-tooltip /><el-table-column label="大小" width="90"><template #default="{row}">{{ Math.ceil(row.size/1024) }} KB</template></el-table-column>
      </el-table>
      <small v-if="hasRun || hasCounts">重新提取将统计整个共享目录（含子文件夹），不受列表勾选限制。</small>
      <small v-if="available.length">共 {{ available.length }} 份，已选 {{ selected.length }} 份。共享路径由当前应用服务器读取。</small>
    </div>
    <small>Excel／ET 页数只计可见工作表，勾选隐藏内容只影响字数。PPT／DPS 页数为幻灯片数量。</small>
    <div class="counter-options">
      <el-button type="primary" :disabled="busy || !canStart" :loading="busy" @click="start(false)">开始统计</el-button>
      <el-button v-if="hasRun || hasCounts || folderPicked" :disabled="busy || discovering || (source==='upload' ? !files.length : !path.trim())" @click="start(true)">重新提取工作量</el-button>
      <el-button v-if="busy" type="danger" plain :loading="cancelling" @click="cancel">取消统计</el-button>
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
            <template v-if="canSelectBankVariant">
              银行流水 <strong v-if="currentCertificate.review" style="color:#c62828">需人工核实</strong>
              <BankVariantSelect :model-value="currentCertificate.variant" :append-to="dimensionTarget"
                @visible-change="syncDimensionTarget" @update:model-value="variant => emit('bank-variant', variant)" />
            </template>
            <template v-else>{{ row.certificate?.category || '—' }} <strong v-if="row.certificate?.review" style="color:#c62828">需人工核实</strong></template>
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
      <div v-if="result.recount" class="counter-apply">
        <el-button type="primary" :disabled="!!result.failed_files || !result.counted_files || (hasOcr && !ocrConfirmed)"
          @click="replaceWorkload">确认覆盖我司工作量</el-button>
        <small>仅覆盖本次取得的统计项，保留其他数值和原文件信息。也可在下方单独回填。</small>
      </div>
      <div v-if="result.status === 'completed'" ref="applyPanel" class="counter-apply">
        <el-select v-model="dimension" aria-label="统计结果回填维度" style="width:140px"
          :append-to="dimensionTarget" @visible-change="syncDimensionTarget">
          <el-option label="预统计" value="preliminary" />
          <el-option label="我司统计" value="company" />
        </el-select>
        <select v-model="metric" aria-label="统计结果回填口径" class="counter-metric-select"><option v-for="item in metrics" :key="item.key" :value="item.key">{{ item.label }}</option></select>
        <el-button :disabled="!canApply" @click="apply">回填统计结果</el-button><small v-if="result.failed_files">存在未成功统计的文件，请处理后重新统计，避免回填不完整总量。</small>
        <small v-else-if="metric === 'pages' && result.pages == null">部分文件无法取得页数，可选择“份数”回填，页数请手动核对。</small>
      </div>
      <div v-if="replacing" class="counter-apply"><el-alert title="该字段已有统计。确认后只替换所选字段，其他统计保留。回填后仍需保存。" type="warning" :closable="false" /><el-button @click="replacing=false">取消替换</el-button><el-button type="primary" @click="confirmApply">确认替换统计</el-button></div>
    </template>
  </section>
</template>
<script setup>
import {computed, onBeforeUnmount, ref, watch} from 'vue'
import api from '@/api'
import {recountFiles,cancelDocumentCount, uploadDocumentCount} from '@/api/documentWordCounts'
import {workloadTotals} from '@/utils/translationFileCounts'
import {extractedCertificate} from '@/utils/translationCertificate'
import {documentCountOptions, extractedDocuments} from '@/utils/folderExtraction'
import EmbeddedImageReport from './EmbeddedImageReport.vue'
import DocumentExtractionOptions from './DocumentExtractionOptions.vue'
import BankVariantSelect from './BankVariantSelect.vue'
import {FILE_WORD_COUNT_METRICS} from '@/utils/wordCountMatrix'
const emit = defineEmits(['apply', 'file-name', 'certificate', 'bank-variant'])
const props = defineProps({certificate:Boolean,currentCertificate:Object,currentMatrix: {type:Object, default:()=>({})}})
const source=ref('upload'), path=ref(''), recursive=ref(true), files=ref([]), available=ref([]), selected=ref([])
const mode = ref('full')
const countOptions = ref({})
const pagesOnly = computed(() => mode.value === 'pages_only')
const metrics = computed(() => pagesOnly.value
  ? FILE_WORD_COUNT_METRICS.filter(item => ['documents', 'pages'].includes(item.key))
  : FILE_WORD_COUNT_METRICS)
const busy=ref(false), cancelling=ref(false), discovering=ref(false), error=ref(''), notice=ref(''), result=ref(null)
const currentJobId=ref('')
// 统计工具仅能把单个文件的分类带到当前订单。多文件合计不替各文件指定同一版本。
const canSelectBankVariant=computed(()=>props.currentCertificate?.category==='银行流水'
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
const canStart=computed(()=>!discovering.value && (source.value==='upload' ? files.value.length>0 : selected.value.length>0))
function clearDiscovery(){available.value=[];selected.value=[]}
function pickFiles(event){files.value=Array.from(event.target.files || [])}
function isAbortError(exc){return exc?.code==='ERR_CANCELED' || exc?.name==='CanceledError' || exc?.name==='AbortError'}
function detail(exc){return exc?.detail || exc?.response?.data?.detail || exc?.message || '统计失败，请重试'}
async function discover(){
  discovering.value=true;error.value='';notice.value='';clearDiscovery();const requestedPath=path.value, requestedRecursive=recursive.value
  try{const data=await api.post('/document-word-count/discover',{path:path.value,recursive:recursive.value},{timeout:60000});if(path.value!==requestedPath || recursive.value!==requestedRecursive)return;available.value=data.files;if(!data.files.length)error.value='未找到支持的文件，请检查目录或访问权限'}catch(exc){error.value=detail(exc)}finally{discovering.value=false}
}
const hasRun=ref(false)
const folderPicked=computed(()=>source.value==='upload' && !!files.value[0]?.webkitRelativePath)
const hasCounts=computed(()=>['company','preliminary'].some(key=>Object.values(props.currentMatrix?.[key] || {}).some(value=>value!=null)))
function replaceWorkload(){
  const values=workloadTotals(result.value.files,mode.value)
  if(props.certificate && pagesOnly.value && props.currentMatrix?.company?.documents!=null)delete values.documents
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
function fillCertificate(data, sourceKey){
  if (!props.certificate || pagesOnly.value || data.status!=='completed' || data.files?.length!==1)return
  const [file]=data.files
  const classification=extractedCertificate(data.files)
  if(!classification)return
  if(file.status==='counted')classification.documents=extractedDocuments(file)
  emit('certificate',classification,sourceKey)
}
async function start(refresh=false){
  if(refresh || folderPicked.value){
    const token=++runToken
    requestController=new AbortController()
    currentJobId.value=''
    busy.value=true;result.value=null;error.value='';notice.value='';ocrConfirmed.value=false;replacing.value=false
    try{
      const filesRead=await recountFiles(path.value,source.value==='upload'?files.value:null,
        requestController.signal,documentCountOptions(mode.value,countOptions.value,props.certificate))
      if(!active || token!==runToken)return
      const success=filesRead.filter(file=>file.status==='counted')
      result.value=normalizeCountResult({recount:true,files:filesRead,total:filesRead.length,completed:filesRead.length,
        counted_files:success.length,failed_files:filesRead.length-success.length,status:'completed',
        documents:success.reduce((sum,file)=>sum+extractedDocuments(file),0)})
      if(filesRead.length===1)fillCertificate(result.value,fileSourceKey(filesRead[0].name))
      notice.value='已重新统计全部 '+filesRead.length+' 个文件，核对后回填工作量。'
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
    const names = source.value === 'upload' ? files.value.map(file => file.name) : selected.value.map(file => file.relative_path)
    let response
    if(source.value==='upload'){
      response = await uploadDocumentCount(files.value, requestController.signal, options)
    }else response=await api.post('/document-word-count/paths',{path:path.value,relative_paths:names,...options},{timeout:60000,signal:requestController.signal})
    if(!active || token!==runToken)return
    if (!hasRun.value && names.length === 1) emit('file-name', names[0].split(/[\\/]/).pop())
    currentJobId.value=response.job_id
    await poll(response.job_id, token, fileSourceKey(names[0]))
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
  for (const {key} of metrics.value) {
    if (totals[key] == null) {
      totals[key] = counted.length && counted.every(file => Number.isSafeInteger(file[key]))
        ? counted.reduce((total, file) => total + file[key], 0) : null
    }
  }
  return totals
}
async function poll(id, token, sourceKey){
  if(!active || token!==runToken)return
  try{
    const data=await api.get(`/document-word-count/jobs/${id}`,{signal:requestController?.signal})
    if(!active || token!==runToken)return
    result.value=normalizeCountResult(data)
    if(['completed','failed','cancelled'].includes(data.status)){
      busy.value=false;currentJobId.value=''
      if(data.status==='completed')hasRun.value=true
      fillCertificate(data,sourceKey)
      if(data.status==='failed')error.value='任务中断，请重新统计'
      if(data.status==='cancelled')notice.value='已取消本次工作量统计，可重新选择文件或再次开始。'
      return
    }
    timer=setTimeout(()=>poll(id, token, sourceKey),800)
  }catch(exc){
    if(!active || token!==runToken || isAbortError(exc))return
    error.value=detail(exc);busy.value=false;currentJobId.value=''
  }
}
function formatMetric(value){return Number.isSafeInteger(value) ? value.toLocaleString('zh-CN') : '—'}
const canApply=computed(()=>result.value?.status==='completed' && result.value.counted_files>0 && result.value.failed_files===0 && (!hasOcr.value || ocrConfirmed.value) && Number.isSafeInteger(result.value[metric.value]) && result.value[metric.value]>=0)
function apply(){
  if(!canApply.value)return
  const current=props.currentMatrix?.[dimension.value] || {}
  if(current[metric.value]!=null){replacing.value=true;return}
  confirmApply()
}
function confirmApply(){
  if(!canApply.value)return
  replacing.value=false
  emit('apply',{dimension:dimension.value,metric:metric.value,value:result.value[metric.value],documents:result.value.documents})
}
watch([dimension,metric],()=>{replacing.value=false})
watch(()=>result.value?.completed,()=>{ocrConfirmed.value=false})
watch(mode, () => { metric.value = pagesOnly.value ? 'pages' : 'words' })
watch([source,path,recursive,mode,countOptions,files,selected],()=>{if(!busy.value){result.value=null;error.value='';notice.value='';replacing.value=false;ocrConfirmed.value=false}})
onBeforeUnmount(()=>{
  active=false
  clearTimeout(timer)
  requestController?.abort()
  if(busy.value && currentJobId.value)cancelDocumentCount(currentJobId.value).catch(()=>{})
})
</script>
<style scoped>
.document-counter{border:1px solid var(--el-border-color);border-radius:6px;padding:12px;margin:12px 0;background:var(--el-bg-color)}.counter-heading,.counter-options,.counter-apply{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:8px 0}.counter-heading span,.document-counter small{font-size:12px;color:var(--el-text-color-secondary)}.counter-input{display:grid;gap:8px;margin:10px 0}.counter-summary{padding:10px 0;font-size:13px}.counter-apply{padding-top:8px}.counter-metric-select{width:230px;max-width:100%;height:32px;border:1px solid var(--el-border-color);border-radius:4px;padding:0 8px;background:var(--el-bg-color);color:var(--el-text-color-regular);font:inherit;font-size:13px;cursor:pointer}.counter-metric-select:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:1px}.ocr-preview{padding:12px;display:grid;gap:8px}.counter-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin-bottom:10px}.counter-metric{display:flex;flex-direction:column;gap:6px;padding:10px 8px;background:var(--el-fill-color-light);border:1px solid var(--el-border-color-lighter);border-radius:6px}.counter-metric span{font-size:12px;color:var(--el-text-color-secondary)}.counter-metric strong{font-size:18px;color:var(--el-text-color-primary)}
</style>
