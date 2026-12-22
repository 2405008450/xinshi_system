<template>
  <div class="single-source-extraction">
    <el-button :loading="busy" :disabled="disabled || !path.trim()" @click="extract">提取文件名与工作量</el-button>
    <el-button v-if="!folderImported && (result || Object.values(companyCounts || {}).some(value=>value!=null))"
      :disabled="disabled || busy || !path.trim()" @click="recount">重新提取工作量</el-button>
    <span v-if="busy" role="status">{{ stage }}</span>
    <input ref="fileInput" type="file" hidden />
    <input ref="folderInput" type="file" webkitdirectory multiple hidden />
    <el-alert v-if="notice" :title="notice" :type="noticeType" :closable="false" show-icon>
      <template v-if="showLanLink" #default>
        <el-link href="https://oa.xinshify.com.cn/" target="_blank" rel="noopener noreferrer" type="primary">打开局域网版本：https://oa.xinshify.com.cn/</el-link>
      </template>
    </el-alert>
    <EmbeddedImageReport :report="imageReport" />
    <div v-if="result && certificate && currentCertificate?.category === '银行流水'">
      银行流水版本
      <BankVariantSelect :model-value="currentCertificate.variant" :disabled="disabled || busy"
        style="width:200px;max-width:100%" @update:model-value="variant => emit('bank-variant', variant)" />
    </div>
    <div v-if="result" class="single-source-counts">
      <span v-for="metric in metrics" :key="metric.key">
        {{ metric.label }} {{ result[metric.key]?.toLocaleString('zh-CN') ?? '—' }}
      </span>
    </div>
  </div>
</template>

<script setup>
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import BankVariantSelect from '@/components/common/BankVariantSelect.vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {workloadTotals} from '@/utils/translationFileCounts'
import {extractedCertificate} from '@/utils/translationCertificate'
import { recountFiles, inspectSingleSharedSource, uploadDocumentCount, waitForDocumentCount } from '@/api/documentWordCounts'
import { getLocalizedErrorMessage, getRawErrorDetail } from '@/utils/errorMessages'
import { normalizeFolderRootInput } from '@/utils/translationFolderPaths'
import { translationFileExtension, translationFileNameError } from '@/utils/translationFileName'
import { documentCountOptions, extractionWarning, folderCountableFile, folderExtractionValues, folderExtractionMetrics } from '@/utils/folderExtraction'

const props = defineProps({
  path: { type: String, default: '' },
  extractionMode: { type: String, default: 'full' },
  certificate: Boolean,
  currentCertificate: Object,
  countOptions: Object,
  folderTab: { type: String, default: '新增母子订单' },
  companyCounts: Object,
  disabled: Boolean,
  folderImported: Boolean,
  canApplyCounts: { type: Function, required: true },
})
const emit = defineEmits(['file-name', 'counts', 'image-report', 'certificate', 'bank-variant'])
const wrongFolder = '目录有多个文件或包含子文件夹，请到「新增母子订单」选项卡处理。'
const pagesOnly = computed(() => props.extractionMode === 'pages_only')
const requestOptions = computed(() => documentCountOptions(props.extractionMode, props.countOptions, props.certificate))
const metrics = computed(() => folderExtractionMetrics(props.extractionMode))
const ignoredFile = /^(?:\.ds_store|desktop\.ini|thumbs\.db|~\$.*)$/i
const fileInput = ref(null)
const folderInput = ref(null)
const busy = ref(false)
defineExpose({ busy })
const stage = ref('')
const notice = ref('')
const showLanLink = ref(false)
const noticeType = ref('info')
const result = ref(null)
const imageReport = ref(null)
let controller
let authorizedHandle
let lastAutoCounts = {}

const normalizedPath = value => normalizeFolderRootInput(value).replaceAll('/', '\\')
const comparablePath = value => normalizedPath(value).replace(/\\+$/, '').toLowerCase()
function publish(message, type = 'warning') {
  notice.value = message.replace('「新增母子订单」', '「' + props.folderTab + '」')
  noticeType.value = type
}

function reset() {
  controller?.abort()
  busy.value = false
  notice.value = ''
  showLanLink.value = false
  imageReport.value = null
  result.value = null
}
watch(() => props.path, () => { authorizedHandle = null; reset() }, { flush: 'sync' })
watch(requestOptions, () => {
  const needsRefresh = busy.value || !!result.value
  reset()
  if (needsRefresh) publish(props.certificate && !pagesOnly.value
    ? '请重新点击“提取文件名与工作量”，按凯琛证件规则判断文件类型二级和份数。'
    : '提取选项已变更，请重新点击“提取文件名与工作量”更新统计。', 'info')
}, { flush: 'sync' })
watch(imageReport, value => emit('image-report', value), { flush: 'sync' })
onBeforeUnmount(reset)

function verifyLocalSelection(handle, path) {
  const expected = comparablePath(path)
  if (handle.name.toLowerCase() !== expected.split('\\').at(-1)
      || (handle.path && comparablePath(handle.path) !== expected)) {
    throw new Error('选择的文件或文件夹与原文路径不一致')
  }
}

// 无文件系统句柄的浏览器只能读取本次选择，不能将旧的 File 当作再次授权。
async function readInput(path, directory, signal, all=false) {
  const input = directory ? folderInput.value : fileInput.value
  if (directory && !('webkitdirectory' in input)) throw new Error('当前浏览器不支持读取文件夹，请输入文件的完整路径。')
  const files = await new Promise(resolve => {
    function finish() {
      input.onchange = input.oncancel = null
      signal.removeEventListener('abort', finish)
      resolve(Array.from(input.files || []))
      input.value = ''
    }
    input.onchange = input.oncancel = finish
    signal.addEventListener('abort', finish, { once: true })
    input.click()
  })
  if (!files.length || signal.aborted) return null
  if (!directory) verifyLocalSelection(files[0], path)
  else {
    verifyLocalSelection({ name: files[0].webkitRelativePath.split('/')[0] }, path)
    if(all)return files
    if (files.some(file => file.webkitRelativePath.split('/').length !== 2)) throw new Error(wrongFolder)
  }
  const usable = files.filter(file => !ignoredFile.test(file.name))
  if (!usable.length) throw new Error('原文路径中没有可读取的文件')
  if (usable.length !== 1) throw new Error(wrongFolder)
  return { name: usable[0].name, file: usable[0] }
}

async function readBrowserSource(path, signal) {
  const directory = !translationFileExtension(path.split('\\').at(-1))
  if (directory ? !window.showDirectoryPicker : !window.showOpenFilePicker) {
    return readInput(path, directory, signal)
  }
  // 只在当前表单、同一路径且授权仍有效时复用句柄。每次都重新读取目录和文件。
  let handle = authorizedHandle
  if (handle) {
    const permission = await handle.queryPermission({ mode: 'read' }).catch(() => 'denied')
    if (signal.aborted) return null
    if (permission !== 'granted') handle = authorizedHandle = null
  }
  if (!handle) {
    handle = directory
      ? await window.showDirectoryPicker({ mode: 'read' })
      : (await window.showOpenFilePicker({ multiple: false }))[0]
    if (!handle || signal.aborted) return null
    verifyLocalSelection(handle, path)
    if (handle.queryPermission) authorizedHandle = handle
  }
  let source = handle
  if (directory) {
    source = null
    for await (const entry of handle.values()) {
      if (signal.aborted) return null
      if (entry.kind === 'directory') throw new Error(wrongFolder)
      if (entry.kind !== 'file' || ignoredFile.test(entry.name)) continue
      if (source) throw new Error(wrongFolder)
      source = entry
    }
    if (!source) throw new Error('原文路径中没有可读取的文件')
  }
  return { name: source.name, file: await source.getFile() }
}

function applyClassification(files, name) {
  if (!props.certificate || pagesOnly.value || files.length !== 1) return null
  const certificate = extractedCertificate(files, props.currentCertificate)
  if (certificate) {
    const filename = (name || files[0].name || '').split(/[\\/]/).at(-1)
    emit('certificate', certificate, JSON.stringify(['path', props.path, filename]))
  }
  return certificate
}

async function recount(){
  if(busy.value || props.disabled)return
  controller=new AbortController()
  const {signal}=controller
  const path=normalizedPath(props.path)
  busy.value=true
  stage.value='正在重新统计原文件…'
  notice.value=''
  try{
    let local
    if(!path.startsWith('\\\\')){
      if(!folderCountableFile.test(path))local=await readInput(path,true,signal,true)
      else if(window.xinshiDesktop?.inspectSingleTranslationSource){
        const source=await window.xinshiDesktop.inspectSingleTranslationSource(path)
        if(!source?.bytes)throw Error(source?.message || '未授权读取原文')
        local=[new File([source.bytes],source.name)]
      }else{
        const source=await readBrowserSource(path,signal)
        if(source)local=[source.file]
      }
      if(!local)return
    }
    const files=await recountFiles(path,local,signal,requestOptions.value)
    if(signal.aborted)return
    const classification=applyClassification(files)
    if (classification && files[0].status === 'needs_ocr' && !files[0].metadata_only) {
      publish('已识别文件类型二级为' + classification.category + '。未取得字数，保留原工作量。')
      return
    }
    const values=workloadTotals(files,props.extractionMode)
    const warning=extractionWarning(files)
    if((pagesOnly.value || warning) && props.certificate && props.companyCounts?.documents!=null)delete values.documents
    if(!props.canApplyCounts(values))throw Error('现有统计使用其他计量单位，请先调整')
    lastAutoCounts={}
    result.value=values
    imageReport.value=files.length===1 ? files[0].embedded_images : null
    emit('counts',values)
    if(warning)return publish(warning)
    publish('已重新统计 '+files.length+' 个文件。'+(classification ? '已识别文件类型二级为'+classification.category+'。' : ''),'success')
  }catch(error){
    if(!signal.aborted && error.name!=='AbortError')publish(getLocalizedErrorMessage(error,error.message || '重新统计失败'),'error')
  }finally{if(!signal.aborted)busy.value=false}
}

function extract() {
  if (props.folderImported) {
    publish(wrongFolder)
    return
  }
  const path = normalizedPath(props.path)
  if (path.startsWith('\\\\')) {
    void run((value, signal) => inspectSingleSharedSource(value, signal, requestOptions.value))
  } else if (/^[a-z]:\\/i.test(path) && !/[\x00-\x1f:*?"<>|]/.test(path.slice(2))
    && !path.split('\\').some(part => part === '.' || part === '..')) {
    if (window.xinshiDesktop?.inspectSingleTranslationSource) {
      void run(async value => {
        const source = await window.xinshiDesktop.inspectSingleTranslationSource(value)
        if (!source) return null
        return { name: source.name, message: source.message,
          file: source.bytes ? new File([source.bytes], source.name) : null }
      })
    } else {
      void run(readBrowserSource)
    }
  } else {
    publish('请填写本地文件、文件夹或 UNC 共享的完整路径。')
  }
}

async function run(readSource) {
  if (busy.value || props.disabled) return
  controller = new AbortController()
  const { signal } = controller
  const path = normalizedPath(props.path)
  busy.value = true
  stage.value = '正在提取文件名…'
  notice.value = ''
  showLanLink.value = false
  imageReport.value = null
  result.value = null
  let name
  try {
    const source = await readSource(path, signal)
    if (signal.aborted || !source) return
    const filenameError = translationFileNameError(source.name)
    if (filenameError) throw new Error(filenameError)
    name = source.name
    // 确认唯一文件后先填名称。统计可能较慢，完成时只更新工作量。
    emit('file-name', name)
    let jobId = source.job_id
    let message = source.message
    if (source.file) {
      if (!folderCountableFile.test(name)) message = '该格式暂不支持自动统计'
      else if (source.file.size > 50 * 1024 ** 2) message = '单文件超过 50 MB'
      else {
        stage.value = '正在提交文件统计…'
        jobId = (await uploadDocumentCount([source.file], signal, requestOptions.value)).job_id
      }
    }
    let values = {}
    let needsOcr = false
    if (jobId) {
      stage.value = pagesOnly.value ? '正在提取份数和页数…' : '正在提取份数、页数和字数…'
      const files = await waitForDocumentCount(jobId, signal)
      if (signal.aborted) return
      const [file] = files
      needsOcr = file?.status === 'needs_ocr' || file?.metadata_only
      imageReport.value = file?.embedded_images
      applyClassification(files, name)
      values = folderExtractionValues(file, props.extractionMode)
      message = extractionWarning(files) || file?.message || file?.page_note
    }
    if (signal.aborted) return
    if (!Object.keys(values).length) {
      publish('已填入文件名。' + (message || '未取得有效统计，请手动填写。'))
      return
    }
    result.value = values
    const patch = { ...values }
    const existingDocuments = props.companyCounts?.documents
    const keepDocuments = (!props.certificate || pagesOnly.value || needsOcr) && values.documents != null && existingDocuments != null && existingDocuments !== ''
    if (keepDocuments) delete patch.documents
    const apply = props.canApplyCounts(patch)
    if (apply) {
      // A 切换到 B 重新提取时，清除上次自动带入的旧字数，保留手工更改。
      if (!needsOcr) {
        for (const [key, previous] of Object.entries(lastAutoCounts)) {
          if (!(key in values) && props.companyCounts?.[key] === previous) patch[key] = null
        }
        lastAutoCounts = { ...values }
        if (keepDocuments) delete lastAutoCounts.documents
      }
      if (Object.keys(patch).length) emit('counts', patch)
    }
    if (!apply) publish('已填入文件名。现有我司统计使用其他计量单位，请先调整，再重新提取。')
    else if (Object.keys(values).length < metrics.value.length) publish('已填入文件名和可取得的统计。' + (message || '其余项目请手动补填。'))
    else if (keepDocuments && Number(existingDocuments) !== values.documents) publish('已填入文件名和其他统计，保留原有份数。', 'success')
    else publish(pagesOnly.value ? '已填入文件名、份数和页数，未提取字数。' : '已填入项目名称和我司统计。', 'success')
  } catch (error) {
    if (signal.aborted || error.name === 'AbortError') return
    if (error.name === 'NotFoundError' || error.name === 'NotAllowedError') {
      authorizedHandle = null
      publish('文件已移动或读取权限已失效，请核对原文路径后重新提取。')
      return
    }
    // 云端无法访问局域网共享目录；保留权限校验、目录结构等业务错误的原有提示。
    const rawMessage = String(getRawErrorDetail(error) ?? error.message ?? '')
    if (!name && path.startsWith('\\\\')
      && ['www.oa.xinshify.com.cn', '43.132.156.72'].includes(window.location.hostname)
      && /no such file|\[errno\s+\d+\]|\[winerror\s+\d+\]|permission denied|路径不存在|无法访问|找不到.*路径/i.test(rawMessage)) {
      showLanLink.value = true
      publish('当前使用的是云端版本，无法读取局域网共享文件夹。请连接公司局域网，将系统链接更换为 https://oa.xinshify.com.cn/，登录后重新执行提取。切换前请先保存已填写的内容。', 'warning')
      return
    }
    const message = getLocalizedErrorMessage(error, name ? '工作量统计失败' : '读取原文路径失败')
    publish(name ? '已填入文件名。' + message : message, name ? 'warning' : 'error')
  } finally {
    if (!signal.aborted) busy.value = false
  }
}
</script>

<style scoped>
.single-source-extraction { width: 100%; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
.single-source-counts { width: 100%; display: flex; flex-wrap: wrap; gap: 4px 12px; color: var(--el-text-color-regular); }
</style>
