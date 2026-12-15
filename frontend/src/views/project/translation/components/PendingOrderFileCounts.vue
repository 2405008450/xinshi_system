<template>
  <section class="pending-file-counts">
    <div class="count-actions">
      <strong>工作量提取</strong>
      <span v-if="busy">已处理 {{ processed }} / {{ targets.length }} 个文件</span>
      <span v-else-if="results.length">已完成，成功 {{ successful.length - partialCount }} 个<span v-if="partialCount">，部分成功 {{ partialCount }} 个</span>，无法统计 {{ results.length - successful.length }} 个</span>
      <span v-else>等待取得文件</span>
      <el-button v-if="!recount && !busy && canStart && (error || results.length)" link type="primary" @click="start(true)">重新提取工作量</el-button>
      <small v-if="appendToProject">按相对路径匹配，子订单编号以导入结果为准。</small>
    </div>
    <div v-if="plan.sourceKind === 'local' && !sources.size" class="count-actions">
      <el-button @click="folderInput.click()">选择同一文件夹继续统计</el-button>
      <input ref="folderInput" type="file" webkitdirectory multiple hidden @change="selectFolder" />
      <span>当前桌面客户端未提供文件读取权限。</span>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-progress v-if="busy || results.length" :percentage="Math.min(100, Math.round(processed / Math.max(1, targets.length) * 100))" />
    <template v-if="results.length">
      <small v-if="!recount">{{certificate ? '文件类型二级可下拉选择或输入关键词查找。银行流水请手动选择柜台打印版或下载版。' : ''}}点击工作量数值或“—”可修改，按回车确认。应用后带入对应子订单。</small>
      <el-table :data="results" row-key="id" border max-height="320" size="small">
        <el-table-column v-if="!appendToProject" prop="orderNo" label="子订单号" min-width="165" />
        <el-table-column prop="path" label="相对路径" min-width="220" show-overflow-tooltip />
        <el-table-column v-if="certificate && !recount" label="文件类型二级" min-width="210">
          <template #default="{row}">
            <CertificateField :model-value="row.certificate" :disabled="disabled" @update:model-value="value=>setCategory(row,value)" />
          </template>
        </el-table-column>
        <el-table-column v-if="recount && certificate && hasBankRows" label="银行流水版本" min-width="190">
          <template #default="{row}">
            <BankVariantSelect v-if="bankRows.has(row.id)" :model-value="bankRows.get(row.id).variant"
              :disabled="disabled" @update:model-value="variant => emit('variant', row, variant)" />
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column v-if="results.some(row => row.images)" label="内嵌图片" min-width="250">
          <template #default="{row}"><EmbeddedImageReport :report="row.images" /></template>
        </el-table-column>
        <el-table-column v-for="metric in metrics" :key="metric.key" :label="metric.label" :min-width="Math.max(108,metric.width)">
          <template #default="{ row }">
            <span v-if="recount">{{ row.values?.[metric.key]?.toLocaleString('zh-CN') ?? '—' }}</span>
            <input v-else-if="editing?.id===row.id && editing.key===metric.key" v-focus-count
              class="count-cell editing" inputmode="numeric" maxlength="10" :aria-label="row.path+' '+metric.label"
              :value="row.values?.[metric.key] ?? ''" :disabled="disabled"
              @input="setCount(row,metric.key,$event.target)" @blur="editing=null"
              @keydown.enter.stop.prevent="$event.target.blur()" @keydown.esc.stop.prevent="cancelEdit(row,metric.key)" />
            <button v-else type="button" class="count-cell" :disabled="disabled" :title="row.path+' · 修改'+metric.label"
              @click="editing={id:row.id,key:metric.key,before:row.values?.[metric.key]}">{{ row.values?.[metric.key]?.toLocaleString('zh-CN') ?? '—' }}</button>
          </template>
        </el-table-column>
        <el-table-column prop="message" label="状态／说明" min-width="175" />
      </el-table>
      <small v-if="recount">已按原路径回填统计，未取得的指标保留原值。</small>
    </template>
  </section>
</template>

<script setup>
import EmbeddedImageReport from '@/components/common/EmbeddedImageReport.vue'
import CertificateField from '@/components/common/CertificateField.vue'
import BankVariantSelect from '@/components/common/BankVariantSelect.vue'
import { certificateSelection } from '@/utils/translationCertificate'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import api from '@/api'
import { uploadDocumentCount, waitForDocumentCount } from '@/api/documentWordCounts'
import { documentCountOptions, folderExtractionMetrics, folderCountableFile, folderExtractionValues } from '@/utils/folderExtraction'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { selectedFolderName } from '@/utils/translationFolderPaths'
import { countFileBatches, countPathKey, orderFileTargets } from '@/utils/translationFileCounts'

const props = defineProps({
  plan: { type: Object, required: true },
  rows: { type: Array, required: true },
  localFolderFiles: Map,
  uncListing: Promise,
  extractionMode: {type:String,default:'full'},
  certificate: Boolean,
  countOptions: Object,
  appendToProject: Boolean,
  recount: Boolean,
  disabled: Boolean,
})
const emit = defineEmits(['state', 'variant'])
const bankRows = computed(() => new Map(props.rows.filter(row => row.certificate?.category === '银行流水')
  .map(row => [row.id, row.certificate])))
const hasBankRows = computed(() => results.value.some(row => bankRows.value.has(row.id)))
const folderInput = ref(null)
const sources = shallowRef(localSources(props.localFolderFiles || []))
const results = ref([])
const error = ref('')
const busy = ref(false)
const processed = ref(0)
let controller
const targets = computed(() => orderFileTargets(props.rows, props.plan.rootPath))
const canStart = computed(() => targets.value.length > 0 && (props.plan.sourceKind === 'unc' || sources.value.size > 0))
const successful = computed(() => results.value.filter(row => row.values))
const partialCount = computed(() => successful.value.filter(row => row.status === 'partial').length)
const metrics = computed(() => folderExtractionMetrics(props.extractionMode))
const editing=ref(null)
const vFocusCount={mounted(input){input.focus();input.select()}}
function publish(){
  emit('state',{busy:false,items:results.value.filter(row=>row.values || row.certificate),counted:successful.value.length})
}
function setCategory(row,value){
  row.certificate=value
  row.manualCategory=true
  publish()
}
function updateCount(row,key,value){
  const values={...row.values}
  if(value==null)delete values[key]
  else values[key]=value
  const filled=Object.keys(values).length
  row.values=filled ? values : undefined
  row.status=!filled?'failed':filled===metrics.value.length?'counted':'partial'
  row.message=!filled?'待补填':row.status==='counted'?'已人工调整':'部分已填写'
  publish()
}
function setCount(row,key,input){
  if(!/^\d*$/.test(input.value)){
    input.value=row.values?.[key] ?? ''
    return
  }
  updateCount(row,key,input.value===''?undefined:Number(input.value))
}
function cancelEdit(row,key){
  updateCount(row,key,editing.value.before)
  editing.value=null
}

function localSources(files) {
  return new Map(Array.from(files, ([path, file]) => [countPathKey(path.slice(path.indexOf('/') + 1)), file]))
}

function selectFolder(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length) return
  results.value = []
  const folder = files[0].webkitRelativePath.split('/')[0]
  if (countPathKey(folder) !== countPathKey(selectedFolderName(props.plan.entries))) {
    error.value = '所选文件夹名称与订单根文件夹不一致，请重新选择。'
    return
  }
  sources.value = localSources(files.map(file => [file.webkitRelativePath, file]))
  error.value = ''
}

watch(canStart, ready => { if (ready) start() }, { immediate: true })
onBeforeUnmount(() => controller?.abort())

async function countBatch(batch, unc, signal, done, refresh) {
  const options = documentCountOptions(props.extractionMode, props.countOptions, props.certificate)
  const config = { signal, timeout: 120000 }
  let request
  if (unc) {
    request = api.post('/document-word-count/paths', {
      path: props.plan.rootPath, relative_paths: batch.map(item => item.sourcePath), ...options, refresh,
    }, config)
  } else {
    request = uploadDocumentCount(batch.map(item => item.file), signal, options)
  }
  const { job_id: id } = await request
  return waitForDocumentCount(id, signal, job => {
    processed.value = done + (job.completed ?? job.files?.length ?? 0)
  })
}

async function start(refresh = props.recount) {
  if (busy.value || !canStart.value) return
  controller = new AbortController()
  const { signal } = controller
  const unc = props.plan.sourceKind === 'unc'
  const currentTargets = targets.value
  const previousTypes=new Map(results.value.filter(row=>row.manualCategory || (refresh && row.certificate))
    .map(row=>[row.fullPath,row.certificate]))
  editing.value=null
  const output = new Map()
  const ready = []
  const fail = ({ id, orderNo, path, fullPath }, message, images) => {
    output.set(id, { id, orderNo, path, fullPath, status: 'failed', message, images })
  }
  results.value = []
  error.value = ''
  processed.value = 0
  busy.value = true
  emit('state', { busy: true, items: [] })
  try {
    let listing = []
    if (unc) {
      const response = (!refresh && await props.uncListing) || await api.post('/document-word-count/discover', {
        path: props.plan.rootPath, recursive: true,
      }, { signal, timeout: 60000 })
      listing = response.files
    }
    if(refresh && unc){
      const known=new Set(currentTargets.map(item=>countPathKey(item.path)))
      const extra=listing.filter(file=>!known.has(countPathKey(file.relative_path)))
      if(extra.length)error.value=extra.length+' 个文件没有对应订单，未新增订单'
    }
    const shared = new Map(listing.map(file => [countPathKey(file.relative_path), file]))
    for (const item of currentTargets) {
      if (signal.aborted) return
      if (!folderCountableFile.test(item.path)) {
        fail(item, '该格式暂不支持自动统计')
        continue
      }
      const key = countPathKey(item.path)
      const source = unc ? shared.get(key) : sources.value.get(key)
      if (!source) {
        fail(item, '未找到与订单路径对应的文件')
        continue
      }
      try {
        const file = source.getSize ? null : source.getFile ? await source.getFile() : source
        const size = file?.size ?? await source.getSize()
        if (size > 50 * 1024 ** 2) {
          fail(item, '单文件超过 50 MB')
          continue
        }
        ready.push({ ...item, file, getFile: file ? null : source.getFile, sourcePath: source.relative_path, size })
      } catch {
        fail(item, '无法读取文件，请重新选择')
      }
    }
    processed.value = output.size
    for (const batch of countFileBatches(ready)) {
      if (signal.aborted) return
      const inputs = []
      for (const item of batch) {
        if (signal.aborted) return
        try {
          inputs.push(item.getFile ? { ...item, file: await item.getFile() } : item)
        } catch {
          fail(item, '无法读取文件正文')
        }
      }
      if (!inputs.length) { processed.value = output.size; continue }
      try {
        const files = await countBatch(inputs, unc, signal, output.size, refresh)
        const counts = new Map(files.map(file => [unc ? countPathKey(file.name) : file.file_index, file]))
        inputs.forEach((item, index) => {
          const statistics = counts.get(unc ? countPathKey(item.sourcePath) : index)
          const values = folderExtractionValues(statistics, props.extractionMode)
          const available = Object.keys(values).length
          if (available && (!refresh || statistics?.status === 'counted')) {
            const { id, orderNo, path, fullPath } = item
            const complete = available === metrics.value.length
            output.set(id, { id, orderNo, path, fullPath, values,
              certificate: !props.recount && statistics?.certificate ? certificateSelection(statistics.certificate) : undefined,
              images: statistics?.embedded_images,
              status: complete ? 'counted' : 'partial', message: [complete ? '完成' : '部分口径无法统计', statistics?.page_note].filter(Boolean).join('；') })
          } else {
            fail(item, statistics?.message || '没有收到有效统计结果', statistics?.embedded_images)
          }
        })
      } catch (exception) {
        if (signal.aborted) return
        const message = getLocalizedErrorMessage(exception, '统计失败，请重试')
        error.value = message
        inputs.forEach(item => fail(item, message))
      }
      processed.value = output.size
    }
  } catch (exception) {
    if (!signal.aborted) {
      error.value = getLocalizedErrorMessage(exception, '读取文件列表失败')
      currentTargets.filter(item => !output.has(item.id)).forEach(item => fail(item, error.value))
    }
  } finally {
    if (!signal.aborted) {
      results.value = currentTargets.map(item => output.get(item.id)).filter(Boolean)
      for(const row of results.value){
        if(previousTypes.has(row.fullPath)){
          row.certificate=previousTypes.get(row.fullPath)
          row.manualCategory=true
        }
      }
      processed.value = results.value.length
      busy.value = false
      publish()
    }
  }
}
</script>

<style scoped>
.pending-file-counts { display: grid; gap: 8px; margin: 12px 0; }
.count-cell{box-sizing:border-box;width:100%;min-height:28px;padding:3px 6px;border:1px solid var(--el-border-color);border-radius:4px;background:#fff;color:inherit;font:inherit;text-align:left;cursor:text}
.count-cell:hover,.count-cell:focus{border-color:var(--el-color-primary);outline:none}
.count-cell.editing{box-shadow:0 0 0 1px var(--el-color-primary)}
.count-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.count-actions span { color: var(--el-text-color-secondary); font-size: 13px; }
</style>
