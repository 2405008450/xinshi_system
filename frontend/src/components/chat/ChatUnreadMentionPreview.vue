<template>
  <button type="button" class="mention-preview-link" :title="title" @click.stop="emit('locate')">
    <b :class="{ broadcast: !personal }">{{ personal ? '提及我' : '全员提及' }}</b>
    <span>{{ title }}</span>
  </button>
</template>

<script setup>
import { computed } from 'vue'
import { unreadMentionPreview } from '@/utils/chatSessionList'
import { screenshotPreview } from '@/utils/screenshotReferences'

const props = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['locate'])
const preview = computed(() => unreadMentionPreview(props.session))
const personal = computed(() => preview.value.personal)
const title = computed(() => {
  const { order, message } = preview.value
  const text = message ? message.senderName + '：' + screenshotPreview(message.preview) : '定位到未读提及'
  return order ? order + ' · ' + text : text
})
</script>

<style scoped>
.mention-preview-link{display:flex;align-items:center;gap:4px;flex:1;min-width:0;border:0;padding:0;background:none;color:var(--chat-text-secondary,#64748b);font:inherit;font-size:12px;cursor:pointer;text-align:left}
.mention-preview-link b{flex:none;color:#dc2626;font-size:11px}
.mention-preview-link .broadcast{color:#b45309}
.mention-preview-link span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mention-preview-link:hover span{text-decoration:underline}
</style>
