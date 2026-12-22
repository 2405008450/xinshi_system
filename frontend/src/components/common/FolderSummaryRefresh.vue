<template>
  <div v-if="error || changes.length" class="summary-refresh" role="status">
    <template v-if="error">
      {{ error }}
      <el-button link type="primary" @click="preview">重新核对</el-button>
    </template>
    <template v-else>
      <strong>下级合计与已保存的工作量不一致</strong>
      <div class="summary-changes">
        <div v-for="row in changes" :key="row.id">
          {{ row.number }}
          <span v-for="cell in row.cells" :key="cell.metric">
            {{ labels[cell.metric] }} {{ cell.before ?? '—' }} → {{ cell.after }}
          </span>
        </div>
      </div>
      <div>按全部已保存的下级文件汇总，将覆盖以上订单的我司统计（含手工填写值）。缺少数据的指标保留原值。</div>
      <el-button size="small" type="warning" :loading="saving" :disabled="disabled" @click="refresh">确认覆盖并刷新</el-button>
      <el-button size="small" :disabled="saving" @click="changes=[]">保留原值</el-button>
    </template>
  </div>
</template>

<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { previewFolderSummary, refreshFolderSummary } from '@/api/wordCountMatrices'
import { FILE_WORD_COUNT_METRICS } from '@/utils/wordCountMatrix'

const props=defineProps({type:String,id:[String,Number],pagesOnly:Boolean,disabled:Boolean,revision:Number})
const emit=defineEmits(['saved','saving'])
const labels=Object.fromEntries(FILE_WORD_COUNT_METRICS.map(item=>[item.key,item.label]))
const changes=ref([]), error=ref(''), saving=ref(false)
let version=0
async function preview(){
  const request=++version
  changes.value=[]
  error.value=''
  try {
    const result=await previewFolderSummary(props.type,props.id,props.pagesOnly)
    if(request===version)changes.value=result
  } catch(e) {
    if(request===version)error.value=e.response?.data?.detail || e.detail || '未能核对下级汇总，原统计未变。'
  }
}
watch(()=>[props.type,props.id,props.pagesOnly,props.revision],preview,{immediate:true})
onBeforeUnmount(()=>version++)
async function refresh(){
  if(saving.value || props.disabled || !changes.value.length)return
  const request=version
  saving.value=true
  emit('saving',true)
  try {
    const updated=await refreshFolderSummary(props.type,props.id,props.pagesOnly,changes.value)
    for(const row of updated)window.dispatchEvent(new CustomEvent('translation-word-count-saved',{
      detail:{entityType:row.type,entityId:row.id}
    }))
    if(request!==version)return
    changes.value=[]
    ElMessage.success('已刷新 '+updated.length+' 个汇总订单的我司统计')
    emit('saved',updated)
  } catch(e) {
    if(request===version)error.value=e.response?.data?.detail || e.detail || '刷新失败，请重新核对汇总。'
  } finally {
    saving.value=false
    emit('saving',false)
  }
}
</script>

<style scoped>
.summary-refresh{padding:8px 12px;margin:6px 0;background:var(--el-color-warning-light-9);color:var(--el-text-color-primary);font-size:13px;line-height:1.6}
.summary-changes{max-height:110px;overflow:auto;font-weight:600}
.summary-changes span{display:inline-block;margin-left:12px}
.summary-refresh .el-button{margin-top:4px}
</style>
