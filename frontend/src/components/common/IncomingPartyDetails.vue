<template>
  <el-popover v-if="original || fields.length" trigger="click" placement="left" :width="760"
    @show="loadSource" @hide="closeSource"
    :popper-style="{maxWidth:'calc(100vw - 32px)'}" popper-class="incoming-party-popover"
    :title="row.payer ? row.payer + ' · 流水详情' : '流水详情'">
    <template #reference>
      <el-button link type="primary" class="party-name" :class="{'party-cell':$slots.default}" title="点击查看流水详情" @click.stop>
        <span :title="row.display_update?.payer?updateTip:undefined" :style="row.display_update?.payer?{color:'#00695c',fontWeight:600}:undefined" :data-field-copy="row.payer ? 'true' : undefined" data-field-copy-label="公司名／对方户名">{{ row.payer || '查看流水详情' }}</span>
        <slot :view="row"/>
      </el-button>
    </template>
    <div class="party-details">
      <div v-if="loading" role="status">正在读取原表{{row.transaction_no?'第'+row.transaction_no+'笔':''}}…</div>
      <div v-else-if="message" class="source-message" role="status">
        {{ message }}
        <el-button v-if="retry" link type="primary" @click="loadSource">重试</el-button>
      </div>
      <el-descriptions v-for="group in groups" :key="group.title" :title="group.title" :column="2" border size="small">
        <el-descriptions-item v-for="(field, index) in group.fields" :key="index" :label="field.label"
          :span="/备注|用途|附言|原文/.test(field.label) || field.value.length > 30 ? 2 : 1">
          <span v-if="row.display_update?.transaction_fields?.some(item=>item.label===field.label&&item.value===field.value)"
            class="party-value" :title="updateTip" style="color:#00695c;font-weight:600">{{ field.value }}</span>
          <span v-else class="party-value">{{ field.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </div>
  </el-popover>
  <span v-else-if="row.payer" data-field-copy="true" data-field-copy-label="公司名／对方户名">{{ row.payer }}</span>
</template>

<script setup>
import {updateTip} from '@/utils/incomingOcr'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import api from '@/api'
import { receiptDetails } from '@/utils/incomingAccounts'
import { sourceRowFields, sourceTableRequest } from '@/utils/incomingSourceRow'
import { formatBusinessDateTime } from '@/utils/dateTime'

const props = defineProps({ row: { type: Object, required: true }, original: Boolean })
const fields = computed(() => receiptDetails(props.row))
const line = computed(() => props.row.source_line || props.row.line)
const source = ref([]), loading = ref(false), message = ref(''), retry = ref(false)
const groups = computed(() => {
  const row = props.row
  const result = []
  if (source.value.length) result.push({ title:row.transaction_no?'原表 · 第'+row.transaction_no+'笔':'原表', fields:source.value })
  const details = fields.value.filter(f => !source.value.some(s => s.label === f.label && s.value === f.value))
  if (props.original && (!source.value.length || row.manual_edit || row.manual_input) && !loading.value) {
    const current = [
      { label:'交易时间', value:row.at && (row.date_only ? row.at.slice(0,10) : formatBusinessDateTime(row.at)) },
      { label:'对方户名', value:row.payer },
      { label:'收入', value:row.amount && [row.currency, row.amount].filter(Boolean).join(' ') },
      { label:'流水号', value:row.serial },
    ]
    details.unshift(...current.filter(f => f.value))
  }
  if (details.length) result.push({ title:props.original ? '核对信息' : '', fields:details })
  return result
})

let request, visible = false
function closeSource() {
  visible = false
  request?.abort()
  loading.value = false
}
watch(() => props.row, () => {
  source.value = []
  message.value = ''
  if (visible) loadSource()
})
onBeforeUnmount(closeSource)
async function loadSource() {
  if (!props.original) return
  visible = true
  request?.abort()
  loading.value = false
  const row = props.row
  source.value = sourceRowFields(null, row)
  message.value = ''
  retry.value = false
  const query = sourceTableRequest(row)
  if (!query || !(line.value > 0)) {
    if (!source.value.length) message.value = row.line < 0 && !row.source_line ? '手工新增的流水没有对应原行' : '未保存对应的原表行'
    return
  }
  const controller = new AbortController()
  request = controller
  loading.value = true
  try {
    const table = await api.get(query.url, { params:query.params, signal:controller.signal })
    if (controller.signal.aborted) return
    if (table?.read_at && row.extracted_at && table.read_at !== row.extracted_at) {
      message.value = '提取批次已变化，请刷新后查看'
      return
    }
    source.value = sourceRowFields(table, row)
    if (!source.value.length) message.value = '原表中未找到对应行'
  } catch {
    if (!controller.signal.aborted) {
      message.value = source.value.length ? '无法读取整表，以下为当时保存的原行' : '未能读取原表'
      retry.value = true
    }
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}
</script>

<style scoped>
.party-name { max-width: 100%; height: auto; text-align: left; padding: 0; }
.party-cell { display:flex; width:100%; justify-content:flex-start; }
.party-cell :deep(> span) { display:block; width:100%; }
.party-cell :slotted(span) { display:block; }
.party-cell :slotted(.party-income) { color:var(--el-text-color-regular); }
.party-cell:hover :slotted(.party-income) { text-decoration:underline; }
.party-name :deep(span), .party-value { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
:global(.incoming-party-popover:not(.app-window-popover--maximized) .app-window-popover__body) {
  box-sizing:border-box;
  max-height:min(560px, calc(100vh - 120px));
}
.party-details :deep(.el-descriptions__label) { width: min(100px, 18vw); }
.party-details :deep(.el-descriptions__header) { margin-bottom:6px; }
.party-details :deep(.el-descriptions__title) { font-size:14px; }
.party-details :deep(.el-descriptions__table) { table-layout:fixed; }
.party-details :deep(.el-descriptions__cell) { overflow-wrap:anywhere; white-space:normal; }
.party-details .el-descriptions + .el-descriptions { margin-top:14px; }
.source-message { color:var(--el-text-color-secondary); margin-bottom:8px; }
:global(.incoming-party-popover .el-popover__title) { overflow-wrap: anywhere; }
</style>
