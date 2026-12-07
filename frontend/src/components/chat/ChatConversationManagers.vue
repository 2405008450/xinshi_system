<template>
  <ChatProjectManagersSummary v-if="target" :key="`${target.type}:${target.id}`" :project-id="target.id" :project-type="target.type" />
  <button v-else-if="error" type="button" class="chat-conversation-managers-retry" @mousedown.stop @click.stop="resolve">经理信息加载失败，重试</button>
</template>
<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import ChatProjectManagersSummary from './ChatProjectManagersSummary.vue'
import { chatRequest } from '@/api/projectChat'
import { loadChatProjectContext } from '@/utils/chatProjectContext'
const props = defineProps({ projectId: String, projectType: String, active: { type: Boolean, default: true } })
const target = ref(null), error = ref(false)
let sequence = 0
async function resolve() {
  const serial = ++sequence
  target.value = null; error.value = false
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
</style>
