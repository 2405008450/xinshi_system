<template>
  <section class="suborder-statistics-grid" data-auto-draft="off">
    <div class="statistics-actions">
      <strong>工作量统计</strong>
      <span>每格可单独选口径，表头可统一切换当前显示行。切换保留原值，选择“按已有统计显示”可恢复逐单显示。Tab 切换输入框，Excel 粘贴按每格当前口径填写。分钟和小时二选一。<template v-if="local">按目录建单时请在文件行填写，确认后汇总至母订单。方向子订单请通过“调整工作量统计”单独修改。</template><template v-else>各订单独立填报。</template></span>
      <el-button v-if="hasNestedRows" @click="subOrdersCollapsed=!subOrdersCollapsed">{{subOrdersCollapsed?'展开子订单/子编号':'折叠子订单/子编号'}}</el-button>
      <el-button :loading="saving" :disabled="!editable || !pendingCount" type="primary" @click="save">{{ local?'暂存工作量':'保存工作量' }}（{{ pendingCount }} 单）</el-button>
    </div>
    <p v-if="failure" role="alert" class="statistics-error">{{ failure }}</p>
    <div class="statistics-scroll"><table ref="grid"><thead><tr>
      <th class="statistics-index">序号</th>
      <th>子订单号</th>
      <th>项目名称</th>
      <th v-if="certificateClient">文件类型二级</th>
      <th class="statistics-relative-path">相对路径</th>
      <th class="statistics-language-pair">翻译方向</th>
      <th v-for="dim in dimensions" :key="dim.key" class="statistics-dimension">
        {{ dim.label }}
        <select :value="columnMetrics[dim.key]" :aria-label="dim.label+'统计口径'" :disabled="saving"
          title="统一切换当前显示行的口径，保留各项数值" @change="setColumnMetric(dim.key, $event)">
          <option value="mixed" disabled>多种口径</option>
          <option value="auto">按已有统计显示</option>
          <option v-for="item in metricOptions" :value="item.key" :key="item.key">{{ item.label }}</option>
        </select>
      </th>
    </tr></thead>
      <tbody>
        <tr v-for="(row, r) in displayedRows" :key="row.id">
          <td class="statistics-index">{{ r + 1 }}</td>
          <td>{{ row.subOrderNo }}</td>
          <td :style="{ paddingLeft: (row.subOrderNo.split('.').length - 2) * 16 + 8 + 'px' }">
            {{ row.subProjectName }}
            <template v-if="directionCopy(row)">
              <CollapsibleHint><small class="statistics-copy-hint" :class="{ 'statistics-copy-hint--modified': hasDirectionCountOverride(row) }">
                {{ hasDirectionCountOverride(row) ? '统计已单独调整' : '工作量跟随' + row.wordCountCopySourceLabel }}
              </small></CollapsibleHint>
              <WordCountMatrixPopover v-if="editable" local
                :source-path="inheritedSourcePath(row, rows, rootPath)"
                :model-value="previewMatrices.get(row.id)" :title="row.subOrderNo + ' · 调整工作量统计'"
                :draft-scope="row.subOrderNo + ':' + row.languagePair"
                :pending-draft="directionDrafts[row.id] ?? null"
                @update:pending-draft="directionDrafts[row.id] = $event"
                @update:model-value="adjustDirectionCounts(row, $event)">
                <template #reference><el-button link type="primary" :disabled="saving">调整工作量统计</el-button></template>
              </WordCountMatrixPopover>
              <el-button v-if="editable && hasDirectionCountOverride(row)" link :disabled="saving"
                @click="adjustDirectionCounts(row, directionSource(row))">恢复同步</el-button>
            </template>
          </td>
          <td v-if="certificateClient">
            <span v-if="isFolderSummaryOrder(row, parentNumbers.has(row.subOrderNo))">—</span>
            <OrderCertificateField v-else-if="!local" :row="row" :disabled="!editable || saving" />
            <CertificateField v-else-if="!row.folderInfo && !directionCopy(row)"
              confirm-hint="随母订单保存后生成核实记录。"
              :model-value="certificateFor(row)" :disabled="!editable || saving || splitLocked(row)"
              @update:model-value="value => certificateChanges[row.id]=value" />
            <span v-else>—</span>
          </td>
          <td class="statistics-relative-path">{{ relativePath(row) }}</td>
          <td class="statistics-language-pair">{{ certificateDirection(row.languagePair, certificateClient) || '-' }}</td>
          <td v-for="(dim, c) in dimensions" :key="dim.key" class="statistics-dimension">
            <div class="statistics-cell">
              <ReadonlyField v-if="directionCopy(row)" :model-value="value(row, dim.key)" source="auto"
                placeholder="未填写"
                tooltip="可通过调整工作量统计小窗单独修改"
                :aria-label="row.subOrderNo + ' ' + dim.label" :data-row="r" :data-col="c" />
              <input v-else :value="value(row, dim.key)" :readonly="!editable || splitLocked(row)" :disabled="saving || regionLocked(row, dim.key)"
                :title="splitLocked(row) ? '按页分配的工作量由系统维护，请在原单撤销拆页后修改' : undefined"
                :aria-label="row.subOrderNo + ' ' + dim.label" inputmode="decimal" :data-row="r" :data-col="c"
                aria-keyshortcuts="Alt+ArrowDown" title="Alt + ↓ 切换到统计口径"
                @input="setValue(row, dim.key, $event.target.value)" @paste="paste($event, r, c)"
                @keydown.enter.prevent="focus(r + 1, c)" @keydown.down.exact.prevent="focus(r + 1, c)"
                @keydown.alt.down.prevent="$event.target.nextElementSibling.focus()"
                @keydown.up.prevent="focus(r - 1, c)" @keydown.left.prevent="focus(r, c - 1)" @keydown.right.prevent="focus(r, c + 1)" />
              <select :value="metricFor(row, dim.key)" :aria-label="row.subOrderNo + ' ' + dim.label + '统计口径'"
                :title="metricLabels[metricFor(row, dim.key)]" :disabled="saving"
                :tabindex="editable && !directionCopy(row) && !regionLocked(row, dim.key) ? -1 : 0"
                @change="chooseMetric(row, dim.key, $event.target.value)">
                <option v-for="item in metricOptions" :key="item.key" :value="item.key" :title="item.label">{{ item.shortLabel }}</option>
              </select>
            </div>
            <small v-if="regionLocked(row, dim.key)" class="metric-notice">请先清空原时长再更换单位</small>
            <small class="metric-extra">{{ otherValues(row, dim.key) }}</small>
            <template v-if="dim.key === 'company'">
              <small v-if="row.pageSplit" class="split-note">{{ row.pageSplit.label }}</small>
              <template v-if="pageFile(row)">
                <small v-if="local" class="metric-extra">保存项目后可查看逐页字数并拆单</small>
                <el-button v-else link type="primary" :disabled="saving" :aria-label="row.subOrderNo + ' 逐页字数'"
                  @click="openPages(row)">逐页字数</el-button>
              </template>
            </template>
          </td>
        </tr>
      </tbody></table></div>
    <PageSplitDialog v-if="pageRow" v-model="pagesOpen" entity-type="suborder" :row="pageRow"
      :editable="editable" @saved="pagesSaved" />
  </section>
</template>
<script setup>
import { certificateDirection } from '@/utils/translationCertificate'
import { isFolderSummaryOrder, recountParentNumbers } from '@/utils/translationFileCounts'
import { inheritedSourcePath } from '@/utils/translationFolderPaths'
import OrderCertificateField from '@/components/common/OrderCertificateField.vue'
import CertificateField from '@/components/common/CertificateField.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,defineAsyncComponent,reactive,ref,shallowRef,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {patchWordCountMatrix} from '@/api/wordCountMatrices'
import {normalizeWordCountMatrix,isWordCountRegionLocked,WORD_COUNT_METRICS as metricOptions} from '@/utils/wordCountMatrix'
import {hasDirectionCountOverride,syncPendingDirectionCounts} from '@/utils/translationChildSubmission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import WordCountMatrixPopover from '@/components/common/WordCountMatrixPopover.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
const props=defineProps({certificateClient:Boolean,rows:{type:Array,default:()=>[]},visibleRows:Array,rootPath:{type:String,default:''},editable:Boolean,local:Boolean})
const emit=defineEmits(['saved'])
const parentNumbers = computed(() => recountParentNumbers(props.rows))
const PageSplitDialog = defineAsyncComponent(() => import('./PageSplitDialog.vue'))
const pageRow = shallowRef(null)
const splitLocked = row => ['source', 'child'].includes(row.pageSplit?.role)
const pagesOpen = ref(false)
const pageFile = row => !row.folderInfo && (['source', 'child'].includes(row.pageSplit?.role)
  || /\.(pdf|pptx?|dps)$/i.test(row.subProjectName || ''))
function openPages(row) {
  if (pendingCount.value) return ElMessage.warning('请先保存表格中修改的工作量，再查看逐页字数。')
  pageRow.value = row
  pagesOpen.value = true
}
function pagesSaved() {
  subOrdersCollapsed.value = false
  emit('saved')
  window.dispatchEvent(new CustomEvent('translation-word-count-saved', {
    detail: { entityType: 'suborder', entityId: pageRow.value.id, pageSplit: true }
  }))
}
const subOrdersCollapsed=ref(false)
const currentRows=computed(()=>props.visibleRows??props.rows)
const rootDepth=computed(()=>Math.min(...currentRows.value.map(row=>row.subOrderNo.split('.').length)))
const hasNestedRows=computed(()=>currentRows.value.some(row=>row.subOrderNo.split('.').length>rootDepth.value))
const displayedRows=computed(()=>subOrdersCollapsed.value?currentRows.value.filter(row=>row.subOrderNo.split('.').length===rootDepth.value):currentRows.value)
const pathRoots=computed(()=>[...new Set([...props.rows.map(item=>item.folderInfo?.rootPath),props.rootPath]
 .filter(Boolean).map(path=>String(path).replace(/\\/g,'/').replace(/\/+$/,'')))].sort((a,b)=>b.length-a.length))
function relativePath(row){
 const full=String(row.networkFilePath||'').replace(/\\/g,'/').replace(/\/+$/,'')
 for(const base of pathRoots.value){
  if(full.toLowerCase()===base.toLowerCase()||full.toLowerCase().startsWith(base.toLowerCase()+'/'))return (base.split('/').at(-1)+full.slice(base.length)).replace(/\//g,'\\')
 }
 return row.folderInfo?.relativePath?.replace(/\//g,'\\')||full.replace(/\//g,'\\')||'-'
}

const dimensions=[{key:'company',label:'我司统计'},{key:'customer',label:'客户统计'},{key:'preliminary',label:'预统计（不用以计算费用）'},{key:'translator_estimate',label:'译员预定'}]
const metricLabels = Object.fromEntries(metricOptions.map(item => [item.key, item.label]))
const matrixKey = dim => dim === 'translator_estimate' ? 'translatorEstimate' : dim
const selections = reactive(new Map())
const emptyMetrics = ref({})
const changes=reactive({}),saving=ref(false),failure=ref(''),grid=ref(null)
const directionDrafts = reactive({})
const certificateChanges = reactive({})
const certificateFor = row => (row.id in certificateChanges) ? certificateChanges[row.id] : row.certificate
const pendingCount=computed(()=>props.rows.filter(row=>changes[row.id] || (row.id in certificateChanges)).length)
// 只计算本单界面预览：把未保存单元格覆盖到副本，各订单保持独立。
// 不修改已登记数据，不把中间汇总行和末级文件重复相加。
const previewMatrices=computed(()=>{
 const rows=props.rows.map(row=>{
  const matrix=normalizeWordCountMatrix(row.wordCountMatrix)
  for(const [dimension,values] of Object.entries(changes[row.id]||{})){
   Object.assign(matrix[matrixKey(dimension)],values)
  }
  return {...row,wordCountMatrix:matrix}
 })
 if (props.local) syncPendingDirectionCounts(rows)
 return new Map(rows.map(row=>[row.id,row.wordCountMatrix]))
})
// 文件提取会附带份数。保留原有的字数、页数主显示，份数在同格的其他统计中展示。
function firstMetric(values) {
  const key = metricOptions.find(item => values?.[item.key] != null)?.key
  return key === 'documents' && values.pages != null ? 'pages' : key
}
// 只在载入订单时确定空格默认口径，避免输入一行后其他空行跟着变动。
watch(() => props.rows, rows => {
  const ids = new Set(rows.map(row => row.id))
  for (const id of selections.keys()) if (!ids.has(id)) selections.delete(id)
  const matrices = previewMatrices.value
  emptyMetrics.value = Object.fromEntries(dimensions.map(({key}) => {
    const units = new Set()
    for (const row of rows) {
      const unit = firstMetric(matrices.get(row.id)?.[matrixKey(key)])
      if (unit) units.add(unit)
      if (units.size > 1) break
    }
    return [key, units.size === 1 ? units.values().next().value : 'words']
  }))
}, { immediate: true })
// 以订单 ID 关联口径，筛选、折叠和排序不会把选择带到另一行。
const cellValues = (row, dim) => previewMatrices.value.get(row.id)?.[matrixKey(dim)]
function metricFor(row, dim) {
  const chosen = selections.get(row.id)?.[dim]
  if (chosen) return chosen
  if (props.certificateClient && dim === 'company' && certificateFor(row) && cellValues(row,dim)?.documents != null) return 'documents'
  return firstMetric(cellValues(row, dim)) ?? emptyMetrics.value[dim]
}
function chooseMetric(row, dim, metric) {
  if (!selections.has(row.id)) selections.set(row.id, {})
  const choices = selections.get(row.id)
  if (metric === 'auto') delete choices[dim]
  else choices[dim] = metric
}
function otherValues(row, dim) {
  const selected = metricFor(row, dim)
  const values = cellValues(row, dim)
  return metricOptions.filter(item => item.key !== selected && values?.[item.key] != null)
    .map(item => item.shortLabel + ' ' + values[item.key].toLocaleString('zh-CN')).join(' · ')
}
const columnMetrics = computed(() => Object.fromEntries(dimensions.map(({key}) => {
  const rows = displayedRows.value
  const first = rows.length ? metricFor(rows[0], key) : 'words'
  return [key, rows.every(row => metricFor(row, key) === first) ? first : 'mixed']
})))
function setColumnMetric(dim, event) {
  const metric = event.target.value
  for (const row of displayedRows.value) chooseMetric(row, dim, metric)
  event.target.value = columnMetrics.value[dim]
}
const directionCopy = row => props.local && Boolean(row.wordCountCopyBaseline)
function directionSource(row) {
 const parentNumber = row.subOrderNo.slice(0, row.subOrderNo.lastIndexOf('.'))
 const parent = props.rows.find(item => item.subOrderNo === parentNumber)
 return normalizeWordCountMatrix(parent ? previewMatrices.value.get(parent.id) : row.wordCountCopyBaseline)
}
function adjustDirectionCounts(row, matrix) {
 const source = directionSource(row)
 row.wordCountMatrix = normalizeWordCountMatrix(matrix)
 row.wordCountCopyBaseline = source
 row.wordCountCopyOverride = JSON.stringify(row.wordCountMatrix) !== JSON.stringify(source)
 delete directionDrafts[row.id]
 emit('saved')
}
const value = (row, dim) => cellValues(row, dim)?.[metricFor(row, dim)] ?? ''
function regionLocked(row, dimension) {
 return ['company', 'customer'].includes(dimension)
  && isWordCountRegionLocked(cellValues(row, dimension), metricFor(row, dimension))
}
function editableMetric(row, dim) {
 if(directionCopy(row)||splitLocked(row)||!props.editable||saving.value||regionLocked(row,dim))return null
 return metricFor(row, dim)
}
function setValue(row,dim,text){
 failure.value=''
 applyCell(row, dim, text, editableMetric(row, dim))
}
function applyCell(row,dim,text,metric){
 if(!metric)return
 const number=text.trim()===''?null:Number(text)
 if(number!==null&&(!Number.isFinite(number)||number<0||number>9999999999||(!['minutes','hours'].includes(metric)&&!Number.isInteger(number)))){
   failure.value ||= row.subOrderNo+' 的'+metricLabels[metric]+'未填入。请填写非负数，除时长外须为整数。'
   return
 }
 // 清空后仍停留在本格原口径，避免下一次输入覆盖本行的其他统计。
 chooseMetric(row,dim,metric)
 changes[row.id]??={}
 const next={...(changes[row.id][dim]||{})}
 if(number!==null){
   if(metric==='minutes')next.hours=null
   if(metric==='hours')next.minutes=null
 }
 next[metric]=number
 changes[row.id][dim]=next
}
function focus(r,c){(grid.value?.querySelector(`input[data-row="${r}"][data-col="${c}"]`)||grid.value?.querySelector(`[data-row="${r}"][data-col="${c}"] input`))?.focus()}
function paste(event,r,c){
 const text=event.clipboardData?.getData('text/plain')||''
 if(!/[\t\r\n]/.test(text))return
 event.preventDefault()
 const lines=text.replace(/\r\n?/g,'\n').replace(/\n$/,'').split('\n')
 // 先按粘贴前的展示状态确定口径，避免每写一格都重新计算全部订单的预览。
 const cells=[]
 for(let i=0;i<lines.length && r+i<displayedRows.value.length;i++){
   const row=displayedRows.value[r+i]
   for(const [j,cell] of lines[i].split('\t',dimensions.length-c).entries()){
     const dim=dimensions[c+j].key
     cells.push({ row, dim, cell, metric:editableMetric(row,dim) })
   }
 }
 failure.value=''
 for(const {row,dim,cell,metric} of cells)applyCell(row,dim,cell,metric)
}
async function save({silent=false}={}){
 if(saving.value||!props.editable)return
 saving.value=true;failure.value=''
 let count=0;const errors=[]
 try{
  for(const id of new Set([...Object.keys(changes), ...Object.keys(certificateChanges)])){
   const dimensionsChanged = changes[id] || {}
   const classification = Object.hasOwn(certificateChanges,id) ? {certificate:certificateChanges[id]} : {}
   const row=props.rows.find(item=>String(item.id)===id)
   if(!row||directionCopy(row)){delete changes[id];delete certificateChanges[id];continue}
   const cells=[]
   for(const [dimension,values] of Object.entries(dimensionsChanged))for(const [metric_type,value] of Object.entries(values))cells.push({scope:'entity',dimension,metric_type,value})
   try{
    if(props.local){
      const matrix=normalizeWordCountMatrix(row.wordCountMatrix)
      for(const cell of cells)matrix[matrixKey(cell.dimension)][cell.metric_type]=cell.value
      row.wordCountMatrix=matrix
      Object.assign(row, classification)
    }else await patchWordCountMatrix('suborder',id,{changes:cells})
    delete certificateChanges[id]
    delete changes[id];count++
   }catch(error){errors.push(getLocalizedErrorMessage(error,'保存失败'))}
  }
  if(count&&!silent){emit('saved');ElMessage.success(props.local?`已暂存${count}单统计，随母订单一起保存`:`已保存${count}单统计`)}
  if(errors.length)failure.value=`${errors.length}单未保存，填写内容已保留：${errors[0]}`
 }finally{saving.value=false}
}
defineExpose({save,pendingCount,saving})
</script>
<style scoped>
.statistics-scroll th,.statistics-scroll td{box-sizing:border-box}
.statistics-relative-path{min-width:216px;max-width:420px;overflow-wrap:anywhere;user-select:text;white-space:pre-wrap}
.statistics-language-pair{min-width:120px;white-space:pre-line;overflow-wrap:anywhere}
.statistics-copy-hint{display:block;color:var(--el-color-primary);margin-top:4px}.statistics-copy-hint--modified{color:var(--el-color-warning)}
.statistics-index{width:60px;min-width:60px;text-align:center}
.statistics-actions span{flex:1 1 400px;line-height:1.6}
.statistics-scroll tr>:nth-child(2){min-width:145px;overflow-wrap:anywhere}
.statistics-scroll tr>:nth-child(3){min-width:142px;overflow-wrap:anywhere}
.statistics-dimension{min-width:184px;width:13%;vertical-align:middle}
.statistics-cell{display:flex;align-items:center;gap:5px}
.statistics-cell input,.statistics-cell :deep(.el-input){min-width:0;flex:1 1 0;border-radius:4px}
.statistics-cell input{padding-inline:4px}
.statistics-cell select{flex:0 0 8em;width:8em;max-width:8em;font-size:12px;padding:6px 2px;color:var(--el-color-primary);border:1px solid #cbd5e1;border-radius:4px;background:#fff}
.metric-extra,.metric-notice{display:block;line-height:1.45;margin-top:4px;font-size:12px}
.metric-extra:empty{display:none}
.metric-notice{color:var(--el-color-warning-dark-2)}
.split-note{display:block;margin:5px 0;color:#865009;line-height:1.45;overflow-wrap:anywhere}
.statistics-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}.statistics-actions span{font-size:12px;color:var(--el-text-color-secondary)}.statistics-scroll{max-height:65vh;overflow:auto}table{border-collapse:collapse;width:100%;min-width:1050px}th,td{border:1px solid #dce3ec;padding:8px;text-align:left}th{background:#f1f5f9;position:sticky;top:0;z-index:1}th select{display:block;width:100%;margin-top:6px;background:white;border:1px solid #cbd5e1;padding:5px}input{width:100%;min-width:100px;box-sizing:border-box;border:1px solid #cbd5e1;padding:8px;background:#fff;color:#334155}input:focus{outline:2px solid #3b82f6}.aggregate{background:#f1f5f9}small{color:#64748b}.statistics-error{color:#dc2626}
</style>
