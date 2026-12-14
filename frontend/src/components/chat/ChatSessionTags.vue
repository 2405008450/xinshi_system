<template>
  <span v-if="bySession.has(sessionKey)" class="session-tags">
    <span v-for="tag in bySession.get(sessionKey)" :key="tag.id" :title="tag.name" :style="{ backgroundColor:tag.color }">{{ tag.name }}</span>
  </span>
</template>
<script setup>
import { useChatSessionTags } from '@/composables/useChatSessionTags'
defineProps({ sessionKey: { type: String, required: true } })
const { bySession } = useChatSessionTags()
</script>
<style scoped>
.session-tags{display:flex;gap:4px;flex-wrap:wrap;min-width:0;margin:2px 0}
.session-tags>span{border-radius:4px;padding:1px 6px;color:white;font-size:11px;line-height:16px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
