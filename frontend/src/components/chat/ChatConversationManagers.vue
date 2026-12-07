<template>
  <span v-if="target" class="chat-conversation-project-meta" @mousedown.stop @dblclick.stop>
    <ChatProjectManagersSummary :key="`${target.type}:${target.id}`" :project-id="target.id" :project-type="target.type" @project-state="projectState=$event" />
    <template v-if="target.type === 'annotation'">
      <ChatAnnotationFilters v-bind="annotationFilters" @change="emit('annotation-filters',$event)" />
      <span class="chat-conversation-project-status" role="status" aria-label="当前项目状态">项目状态：{{ projectState.loading ? '加载中…' : projectState.error ? '暂时无法加载' : getProjectStatusLabel('annotation',projectState.status) }}</span>
    </template>
  </span>
  <button v-else-if="error" type="button" class="chat-conversation-managers-retry" @mousedown.stop @click.stop="resolve">经理信息加载失败，重试</button>
</template>
<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import ChatProjectManagersSummary from './ChatProjectManagersSummary.vue'
import ChatAnnotationFilters from './ChatAnnotationFilters.vue'
import { getProjectStatusLabel } from '@/utils/projectStatus'
import { chatRequest } from '@/api/projectChat'
import { loadChatProjectContext } from '@/utils/chatProjectContext'
const props = defineProps({ projectId: String, projectType: String, active: { type: Boolean, default: true }, annotationFilters: { type: Object, default: () => ({mine:false,statuses:[]}) } })
const emit = defineEmits(['annotation-filters'])
const target = ref(null), error = ref(false)
const projectState = ref({loading:true})
let sequence = 0
async function resolve() {
  const serial = ++sequence
  target.value = null; error.value = false; projectState.value = {loading:true}
  if (!props.active || !props.projectId) return
  if (['annotation', 'translation'].includes(props.projectType)) { target.value = { type: props.projectType, id: props.projectId }; return }
  if (props.projectType !== 'discussion') return
  try {
    const path = `conversations/discussion/${props.projectId}/project-context`
    const data = await loadChatProjectContext(path, () => chatRequest(path))
    if (serial === sequence && ['annotation', 'translation'].includes(data.project?.type)) target.value = data.project
  } catch { if (serial === sequence) error.value = true }
}
watch(() => [props.projectId, props.projectType, props.active], resolve, { immediate: true })
onBeforeUnmount(() => { sequence++ })
</script>
<style scoped>
.chat-conversation-managers-retry{border:0;background:none;padding:0;font:inherit;font-size:12px;color:#475569;cursor:pointer}
.chat-conversation-project-meta{display:inline-flex;align-items:center;flex-wrap:wrap;gap:5px 10px;min-width:0;max-width:100%}
.chat-conversation-project-status{font-size:11px;line-height:20px;color:#64748b;white-space:nowrap}
</style>
