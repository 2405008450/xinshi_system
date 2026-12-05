<template>
  <span v-if="count" class="chat-direct-session-unread" role="status" :aria-label="`${count} 条私聊未读消息`" :title="`${count} 条未读消息`">{{count>99?'99+':count}}</span>
  <span v-else-if="session.manualUnread" class="chat-direct-session-manual-unread" role="status" aria-label="已标为未读" title="已标为未读" />
</template>
<script setup>
import {computed} from 'vue'
import {directUnreadCount} from '@/utils/chatSessionList'
const props=defineProps({session:{type:Object,required:true}})
const count=computed(()=>directUnreadCount([props.session]))
</script>
<style scoped>
.chat-direct-session-unread{display:inline-flex;align-items:center;justify-content:center;flex:none;min-width:18px;height:18px;box-sizing:border-box;padding:0 5px;border-radius:10px;background:#dc2626;color:#fff;font-size:11px;font-weight:600;line-height:18px;font-variant-numeric:tabular-nums}
.chat-direct-session-manual-unread{display:inline-block;flex:none;width:8px;height:8px;border-radius:50%;background:#ef4444;margin:0 2px}
</style>
