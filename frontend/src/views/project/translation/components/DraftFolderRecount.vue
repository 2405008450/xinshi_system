<template>
  <el-button :disabled="disabled || busy" @click="begin">重新提取工作量</el-button>
  <PendingOrderFileCounts v-if="snapshot" :key="run" recount :plan="snapshot.plan" :rows="snapshot.rows"
    :extraction-mode="snapshot.mode" :count-options="snapshot.options" :certificate="certificate" :disabled="disabled"
    @state="apply" @category="setCategory" />
</template>
<script setup>
import {ref,shallowRef,watch} from 'vue'
import {pendingChildRows,aggregatePendingStatistics} from '@/utils/translationChildSubmission'
import {normalizeWordCountMatrix} from '@/utils/wordCountMatrix'
import {certificateSelection} from '@/utils/translationCertificate'
import PendingOrderFileCounts from './PendingOrderFileCounts.vue'
const props=defineProps({form:Object,options:Object,certificate:Boolean,disabled:Boolean})
const emit=defineEmits(['updated'])
const snapshot=shallowRef(null),run=ref(0),busy=ref(false)
watch(()=>[props.form.pendingFolderImport,props.form.originalStoragePath,props.form.fileExtractionMode,props.options],()=>{
  snapshot.value=null
  busy.value=false
})
function begin(){
  const form=props.form
  run.value++
  snapshot.value={plan:form.pendingFolderImport,rows:pendingChildRows(form),mode:form.fileExtractionMode,options:props.options}
}
function setCategory(item, value) {
  if (!snapshot.value || props.disabled || !props.certificate) return
  const row = pendingChildRows(props.form).find(row => row.id === item.id)
  if (!row || row.networkFilePath !== item.fullPath) return
  const details = props.form.pendingSubOrderDetails || {}
  const certificate = certificateSelection(value)
  props.form.pendingSubOrderDetails = { ...details, [row.id]: { ...details[row.id], certificate } }
  snapshot.value = { ...snapshot.value, rows: pendingChildRows(props.form) }
  emit('updated')
}
function apply({busy:running,items}){
  busy.value=running
  if(running || !items.length || props.disabled || !snapshot.value)return
  const form=props.form
  const rows=new Map(pendingChildRows(form).map(row=>[row.id,row]))
  const details={...form.pendingSubOrderDetails}
  let changed=false
  for(const item of items){
    const row=rows.get(item.id)
    if(!row || row.networkFilePath!==item.fullPath)continue
    if(props.certificate && item.certificate && (item.values || item.classified)){
      details[item.id]={...details[item.id],certificate:certificateSelection(item.certificate)}
      changed=true
    }
    if(!item.values)continue
    const matrix=normalizeWordCountMatrix(row.wordCountMatrix)
    const values={...item.values}
    if(props.certificate && snapshot.value.mode==='pages_only' && matrix.company.documents!=null)delete values.documents
    Object.assign(matrix.company,values)
    details[item.id]={...details[item.id],wordCountMatrix:matrix}
    changed=true
  }
  if(!changed)return
  form.pendingSubOrderDetails=details
  const parent=normalizeWordCountMatrix(form.wordCountMatrix)
  const totals=aggregatePendingStatistics(pendingChildRows(form)).company
  for(const key of new Set(items.flatMap(item=>Object.keys(item.values || {})))){
    if(totals[key]!=null)parent.company[key]=totals[key]
  }
  form.wordCountMatrix=parent
  form.wordCountMatrixSource='suborder_aggregate'
  emit('updated')
}
</script>
