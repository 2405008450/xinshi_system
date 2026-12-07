<template>
  <span v-if="target && writable" class="chat-project-status-action" @mousedown.stop="raise" @dblclick.stop>
    <el-config-provider :z-index="popoverZ">
      <ProjectStatusSwitch :key="`${target.type}:${target.id}`" :project-type="target.type" :project-id="target.id" writable trigger-label="调整项目状态" @updated="updated" />
    </el-config-provider>
  </span>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import ProjectStatusSwitch from '@/components/common/ProjectStatusSwitch.vue'
import { chatRequest } from '@/api/projectChat'
import { hasPermission } from '@/utils/permission'
import { loadChatProjectContext } from '@/utils/chatProjectContext'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import { notifyAnnotationManagersUpdated } from '@/utils/annotationManagerSync'
const props = defineProps({ projectType: String, projectId: String, active: { type: Boolean, default: true } })
const emit = defineEmits(['updated'])
const writable = computed(() => hasPermission('projects:write'))
const target = ref(null), popoverZ = ref(100020)
const projectTypes = new Set(['annotation', 'translation', 'interpretation', 'recruitment'])
let sequence = 0
function raise(event) { popoverZ.value = Math.max(100020, chatOverlayZIndex(event.currentTarget)) }
watch(() => [props.projectType, props.projectId, props.active, writable.value], async () => {
  const serial = ++sequence
  target.value = null
  if (!props.active || !props.projectId || !writable.value) return
  if (projectTypes.has(props.projectType)) { target.value = { type: props.projectType, id: props.projectId }; return }
  if (props.projectType !== 'discussion') return
  try {
    const path = `conversations/discussion/${props.projectId}/project-context`
    const data = await loadChatProjectContext(path, () => chatRequest(path))
    if (serial === sequence && projectTypes.has(data.project?.type)) target.value = data.project
  } catch { /* 关联项目入口沿用原窗口的错误提示，不开放不明确的状态操作。 */ }
}, { immediate: true })
function updated(event) {
  if (event.projectType === 'annotation') notifyAnnotationManagersUpdated(event.projectId)
  emit('updated', event)
}
onBeforeUnmount(() => { sequence++ })
</script>
<style scoped>
.chat-project-status-action{display:inline-flex;align-items:center;flex:none}
.chat-project-status-action :deep(.status-switch-button.el-button){width:auto!important;min-width:0!important;margin:0;padding:3px 7px!important;font-size:12px;gap:3px;color:#334155}
</style>
