<template>
  <TranslationChatHeading v-if="translationProject" :project-id="translationProject.id" :order-no="translationProject.orderNo" :discussion-id="projectId" :active="active" title-only />
  <template v-else-if="task && allowed">
    <span class="chat-technical-task-heading">
      <el-button link class="chat-technical-task-number" :loading="opening === 'edit'" :disabled="!!opening" aria-label="编辑技术任务" @mousedown.stop @dblclick.stop @click.stop="open('edit', $event)">{{ task.taskNo }}</el-button>
      <strong> · {{ task.name }}</strong>
    </span>
    <el-button link :loading="opening === 'progress'" :disabled="!!opening" @mousedown.stop @dblclick.stop @click.stop="open('progress', $event)">具体任务与进度</el-button>
  </template>
  <slot v-else />
  <TechnicalDevelopment v-if="dialog" :key="dialog.task.id + dialog.mode" dialog-only :initial-task="dialog.task" :initial-room-id="projectId" :progress-mode="dialog.mode === 'progress'" :research-mode="!!dialog.task.research" :other-research-mode="dialog.task.research?.category === 'other'" :dialog-z-index="dialog.zIndex" @close="dialog = null" @saved="saved" />
</template>
<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { chatRequest } from '@/api/projectChat'
import { getDevelopmentTask } from '@/api/technicalDevelopment'
import { loadChatProjectContext } from '@/utils/chatProjectContext'
import { canViewTechnicalDevelopment } from '@/utils/technicalDevelopmentAccess'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import TranslationChatHeading from './TranslationChatHeading.vue'

const props = defineProps({ projectId: String, projectType: String, active: Boolean })
const TechnicalDevelopment = defineAsyncComponent(() => import('@/views/technology/TechnicalDevelopment.vue'))
const allowed = computed(() => canViewTechnicalDevelopment())
const task = ref(null), dialog = ref(null), opening = ref('')
const translationProject=ref(null)
let sequence = 0
watch(() => [props.projectId, props.projectType, props.active, allowed.value], async (_, __, onCleanup) => {
  const current = ++sequence
  task.value = null; dialog.value = null; opening.value = '';translationProject.value=null
  if (!props.active || props.projectType !== 'discussion') return
  let cancelled = false
  onCleanup(() => { cancelled = true })
  try {
    const path = `conversations/discussion/${props.projectId}/project-context`
    const context = await loadChatProjectContext(path, () => chatRequest(path))
    if (!cancelled && current === sequence){task.value = allowed.value ? context.technicalTask || null : null;translationProject.value=context.project?.type==='translation'?context.project:null}
  } catch { /* 普通会话或无权限时保留原会话标题。 */ }
}, { immediate: true })
async function open(mode, event) {
  if (opening.value || !task.value || !allowed.value) return
  const current = sequence
  const id = task.value.id
  const zIndex = Math.max(100020, chatOverlayZIndex(event.currentTarget) + 4)
  opening.value = mode
  try {
    const detail = await getDevelopmentTask(id)
    if (current === sequence) dialog.value = { mode, task: detail, zIndex }
  } catch (error) {
    if (current === sequence) ElMessage.error(error.detail || error.message || '任务读取失败，请重试')
  } finally { if (current === sequence) opening.value = '' }
}
function saved(value) {
  if (value && task.value?.id === value.id) task.value = { id: value.id, taskNo: value.task_no, name: value.name }
}
onBeforeUnmount(() => { sequence++ })
</script>
<style scoped>
.chat-technical-task-heading{min-width:0;overflow-wrap:anywhere;user-select:text}
.chat-technical-task-number.el-button{height:auto;padding:0;font-size:inherit;font-weight:700;vertical-align:baseline;color:inherit}
.chat-technical-task-number.el-button:hover{text-decoration:underline;color:var(--el-color-primary)}
</style>
