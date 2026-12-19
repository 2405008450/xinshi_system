<template>
  <div v-if="!message.recalledAt && !message.optimisticStatus" class="chat-message-actions" :class="{'is-own': own}">
    <button type="button" class="chat-message-actions__btn" @click="$emit('reply', message)">引用</button>
    <button v-if="!own && acknowledgeEnabled" type="button" class="chat-message-actions__btn" :disabled="acknowledging" :class="{'is-active':message.isAcknowledged}" :title="message.isAcknowledged ? '再次点击可取消收到确认' : '让发送者知道你已确认收到'" @click="$emit('acknowledge',message)">{{ message.isAcknowledged ? '✓ 已收到' : '收到' }}</button>
    <span v-if="message.acknowledgements?.length" class="chat-acknowledgements chat-message-actions__status" :title="message.acknowledgements.map(row => `${row.userName} · ${formatBusinessDateTime(row.acknowledgedAt)}`).join('\n')"><span>{{ visibleAcknowledgements.map(row=>row.userName).join('、') }} 已收到</span><button v-if="message.acknowledgements.length>5" type="button" :aria-expanded="acknowledgementsExpanded" @click="acknowledgementsExpanded=!acknowledgementsExpanded">{{acknowledgementsExpanded?'收起':`展开全部（共${message.acknowledgements.length}人）`}}</button></span>
    <button v-if="message.reply || stats?.replyCount" type="button" class="chat-message-actions__meta-btn" :title="stats?.replyUsers?.map(row=>row.name).join('、')" @click="$emit('references', stats?.replyCount ? message.id : message.reply?.id || message.id, $event)">{{ stats?.hasReplied ? '我已回复 · ' : '' }}{{ stats?.replyCount ? `${stats.replyCount} 条回复` : '查看引用' }}</button>
    <el-popover title="阅读详情" v-if="own && (viewsAvailable === false || stats?.seenCount != null)" trigger="click" placement="top-end" :width="300" :z-index="readerZ" :disabled="viewsAvailable !== true || stats?.seenCount == null" @show="fetchReaders" @hide="readerVersion++">
      <template #reference><button type="button" class="chat-message-actions__meta-btn chat-message-actions__seen" :title="seenTooltip" aria-label="查看已读人数和阅读时间" @click="readerZ = chatOverlayZIndex($event.currentTarget)">{{ viewsAvailable === false ? '已读统计待启用' : `已读 ${stats.seenCount}/${stats.recipientCount}` }}</button></template>
      <strong>阅读详情 · {{ stats?.seenCount || 0 }}/{{ stats?.recipientCount || 0 }} 人已读</strong>
      <CollapsibleHint><p class="chat-reader-hint">不含发送者，显示首次阅读时间（UTC+8）</p></CollapsibleHint>
      <p v-if="readersLoading" class="chat-reader-hint">正在读取阅读详情…</p>
      <el-button v-else-if="readersFailed" link @click="fetchReaders">阅读详情加载失败，点击重试</el-button>
      <el-tabs v-else-if="readerStats" v-model="readerTab" class="chat-reader-tabs">
        <el-tab-pane :label="`已读（${readerStats.seenCount ?? '-'}）`" name="seen">
          <div class="chat-reader-list"><div v-for="reader in readerStats.seenUsers || []" :key="reader.id" class="chat-reader-row"><strong>{{ reader.name }}</strong><time>{{ formatBusinessDateTime(reader.seenAt) }}</time></div><p v-if="!readerStats.seenUsers?.length" class="chat-reader-hint">暂无阅读记录</p></div>
        </el-tab-pane>
        <el-tab-pane :label="`未读（${readerStats.unreadCount ?? '-'}）`" name="unread" lazy>
          <div class="chat-reader-list"><div v-for="reader in readerStats.unreadUsers || []" :key="reader.id" class="chat-reader-row"><strong>{{ reader.name }}</strong></div><p v-if="readerStats.unreadCount == null" class="chat-reader-hint">未读名单暂未加载</p><p v-else-if="!readerStats.unreadCount" class="chat-reader-hint">全部人员已读</p></div>
        </el-tab-pane>
      </el-tabs>
    </el-popover>
  </div>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { computed, ref, watch } from 'vue'
import { chatOverlayZIndex } from '@/utils/chatOverlay'
import { formatBusinessDateTime } from '@/utils/dateTime'
const props = defineProps({ message: {type:Object,required:true}, currentUserId: String, stats: Object, loadReaders: Function, viewsAvailable: {default:null}, acknowledging: Boolean, acknowledgeEnabled: {type:Boolean,default:true} })
defineEmits(['reply','acknowledge','references'])
const own = computed(() => String(props.message.senderUserId) === String(props.currentUserId))
const readerZ = ref(2120)
const readerTab = ref('seen')
const readerStats = ref(null), readersLoading = ref(false), readersFailed = ref(false)
let readerVersion = 0
async function fetchReaders() {
  const version = ++readerVersion
  readersLoading.value = true
  readersFailed.value = false
  try {
    const data = props.loadReaders ? await props.loadReaders(props.message.id) : props.stats
    if (version === readerVersion) readerStats.value = data
  } catch { if (version === readerVersion) readersFailed.value = true }
  finally { if (version === readerVersion) readersLoading.value = false }
}
watch(() => props.message.id, () => { ++readerVersion; readerStats.value = null; readersLoading.value = false })
const acknowledgementsExpanded=ref(false)
const visibleAcknowledgements=computed(()=>acknowledgementsExpanded.value?props.message.acknowledgements||[]:(props.message.acknowledgements||[]).slice(0,5))
watch([()=>props.message.id,()=>(props.message.acknowledgements?.length||0)>5],()=>{acknowledgementsExpanded.value=false})
const seenTooltip = computed(() => props.viewsAvailable === false ? '逐条阅读回执尚未启用；不会按关注状态推算已读' : props.stats?.seenUsers?.length ? props.stats.seenUsers.map(row=>`${row.name} · ${formatBusinessDateTime(row.seenAt)}`).join('\n') : '统计当前其他参与人实际查看此消息的情况，不包含自己')
</script>
<style scoped>
.chat-reader-hint{font-size:11px;color:#64748b;line-height:1.5}.chat-reader-list{max-height:min(280px,40vh);overflow-y:auto}.chat-reader-row{display:flex;flex-direction:column;gap:4px;padding:8px 0;border-bottom:1px solid #e2e8f0}.chat-reader-row time{font-size:11px;color:#64748b}
.chat-message-actions{display:flex;align-items:center;flex-wrap:wrap;gap:4px 6px;margin-top:5px;font-size:11.5px;color:#64748b;line-height:1.4}.chat-message-actions.is-own{justify-content:flex-end}
.chat-message-actions__btn{border:0;border-radius:4px;background:transparent;padding:2px 6px;font:inherit;color:#64748b;cursor:pointer;transition:background-color .12s ease,color .12s ease}
.chat-message-actions__btn:hover{background:#e2e8f0;color:#1e293b}
.chat-message-actions__btn.is-active{background:#dcfce7;color:#15803d;font-weight:500}
.chat-message-actions__btn.is-active:hover{background:#bbf7d0;color:#166534}
.chat-message-actions__btn:disabled{opacity:.5;cursor:wait}
.chat-message-actions__status{display:inline-flex;align-items:center;padding:1px 7px;border-radius:10px;background:#eef2f6;color:#64748b;font-size:11px}
.chat-message-actions__meta-btn{border:0;border-radius:4px;background:transparent;padding:2px 6px;font:inherit;font-size:11px;color:#64748b;cursor:pointer;transition:background-color .12s ease,color .12s ease}
.chat-message-actions__meta-btn:hover{background:#e2e8f0;color:#1e293b}
.chat-message-actions__seen{font-variant-numeric:tabular-nums}
.chat-acknowledgements{display:inline-flex;align-items:baseline;flex-wrap:wrap;gap:4px 8px;max-width:100%;overflow-wrap:anywhere}.chat-acknowledgements>button{white-space:nowrap}
</style>
