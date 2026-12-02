<template>
  <span class="chat-presence" :title="scheduleTitle">
    <span class="chat-desktop-presence" :class="{ 'is-online': online === true }">{{ online === true ? '电脑端在线' : online === false ? '电脑端离线' : loading ? '检测中' : '状态未知' }}</span>
    <span class="chat-work-presence" :class="{ 'is-working': workStatus?.workState === 'working', 'is-on-leave':workStatus?.workState==='on_leave' }">{{ workLabel }}</span>
    <span v-if="online === true && workStatus?.workState === 'off_hours'" class="chat-overtime-presence">加班中</span>
  </span>
</template>
<script setup>
import { computed } from 'vue'
import { workStatusLabel } from '@/utils/chatWorkStatus'
const props = defineProps({ online: { type: Boolean, default: undefined }, loading: Boolean, workStatus: Object })
const workLabel = computed(() => workStatusLabel(props.workStatus, props.loading))
const scheduleTitle = computed(() => [
  '电脑在线依据实时连接或最近120秒的电脑端心跳；无记录时显示未知，不代表已读',
  '加班中表示非班次时间电脑在线',
  props.workStatus?.shiftLabel,
  props.workStatus?.shiftPeriods?.join('、'),
  props.workStatus?.workState==='flexible'?'灵活班次，不按固定班次时段判断在岗':null,
  '按排班、当前请假状态及 UTC+8 判断',
  !props.loading && !props.workStatus?.workState ? '未收到排班字段，请检查前后端是否为同一发布版本；不能据此判断为未排班' : null,
].filter(Boolean).join(' · '))
</script>
<style scoped>
.chat-presence{display:inline-flex;align-items:center;flex-wrap:wrap;gap:4px 8px;font-size:11px;line-height:1.5}
.chat-desktop-presence,.chat-work-presence,.chat-overtime-presence{white-space:nowrap;color:#64748b}
.chat-desktop-presence.is-online,.chat-work-presence.is-working{color:#15803d}
.chat-desktop-presence::before{content:'';display:inline-block;width:5px;height:5px;border-radius:50%;background:currentColor;margin-right:4px;vertical-align:middle}
.chat-work-presence.is-on-leave{color:#526781}
.chat-overtime-presence{color:#526781;border:1px solid #bfd8ee;border-radius:4px;padding:0 4px}
</style>
