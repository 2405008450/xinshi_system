<template>
  <WindowPopover title="客户变更记录" trigger="click" placement="left" :width="760" :show-arrow="false"
    :z-index="zIndex" popper-class="chat-client-history" :popper-options="viewportOptions">
    <template #reference>
      <button type="button" class="chat-converted-client" :aria-label="`${conversion.clientShortName}，查看客户变更记录`"
        title="查看客户变更记录" @mousedown.stop @dblclick.stop @click.stop="raise">{{ conversion.clientShortName }}</button>
    </template>
    <div class="chat-client-history__records">
      <el-descriptions v-for="(record, index) in conversion.history" :key="index" :column="2" border size="small">
        <el-descriptions-item label="变更前">{{ identity(record.before) }}</el-descriptions-item>
        <el-descriptions-item label="变更后">{{ identity(record.after) }}</el-descriptions-item>
        <el-descriptions-item label="操作人">{{ record.actorName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="变更时间">{{ formatBusinessDateTime(record.occurredAt) }}</el-descriptions-item>
      </el-descriptions>
    </div>
  </WindowPopover>
</template>
<script setup>
import { ref } from 'vue'
import WindowPopover from '@/components/common/WindowPopover.vue'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import { formatBusinessDateTime } from '@/utils/dateTime'

defineProps({ conversion: { type: Object, required: true } })
const zIndex = ref(100020)
const viewportOptions = { modifiers: [{ name: 'preventOverflow', options: { rootBoundary: 'viewport', altAxis: true, tether: false, padding: 16 } }] }
function raise(event) {
  zIndex.value = Math.max(100020, chatOverlayZIndex(event.currentTarget))
}
function identity(value) {
  const names = [...new Set([value?.clientShortName, value?.clientName].filter(Boolean))]
  return [...names, value?.customerType].filter(Boolean).join(' · ') || '-'
}
</script>
<style scoped>
.chat-converted-client { padding:0; border:0; background:none; color:#dc2626; font:inherit; cursor:pointer; text-decoration:underline; text-underline-offset:2px; user-select:text; vertical-align:baseline }
.chat-client-history__records { max-height:min(560px,calc(100vh - 120px)); overflow-y:auto; white-space:normal; overflow-wrap:anywhere; text-align:left }
.chat-client-history__records .el-descriptions + .el-descriptions { margin-top:12px }
.chat-client-history__records :deep(.el-descriptions__label) { width:6em; white-space:nowrap }
</style>
<style>
.chat-client-history { max-width:calc(100vw - 32px) }
</style>
