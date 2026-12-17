<template>
  <span class="custom-emoji-image" :class="{ 'is-small': small }">
    <img v-if="src" :src="src" alt="自定义表情" @error="failed = true; release()" />
    <span v-else-if="failed" role="status">表情不可用</span>
    <span v-else role="status">表情加载中</span>
  </span>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { readChatEmoji } from '@/composables/useChatCustomEmojis'

const props = defineProps({ id: { type: String, required: true }, context: Object, small: Boolean })
const src = ref('')
const failed = ref(false)
function release() {
  if (src.value) URL.revokeObjectURL(src.value)
  src.value = ''
}
watch([() => props.id, () => props.context?.messageId, () => props.context?.kind],
  async ([id, messageId, kind], previous, onCleanup) => {
    let cancelled = false
    onCleanup(() => { cancelled = true; release() })
    failed.value = false
    try {
      const blob = await readChatEmoji(id, messageId, kind)
      if (!cancelled) src.value = URL.createObjectURL(blob)
    } catch {
      if (!cancelled) failed.value = true
    }
  }, { immediate: true })
if (typeof window !== 'undefined') window.addEventListener('auth-session-clearing', release)
onBeforeUnmount(() => window.removeEventListener('auth-session-clearing', release))
</script>

<style scoped>
.custom-emoji-image{display:grid;place-items:center;width:108px;max-width:100%;aspect-ratio:1;color:#64748b;font-size:12px;font-weight:400;white-space:normal}
.custom-emoji-image.is-small{width:65px}
.custom-emoji-image img{display:block;width:100%;height:100%;min-width:0;min-height:0;object-fit:contain;border-radius:6px}
</style>
