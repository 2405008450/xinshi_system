<template>
  <div class="chat-mention-inbox">
    <div class="chat-mention-inbox__heading" title="右键可调整排序">
      <span v-if="bySession">{{ keyword ? '搜索结果 · ' : '' }}按会话 · 最新提及在前</span>
      <span v-else>{{ keyword ? '搜索结果' : sortLabel }} · 未读优先</span>
      <small>{{ total }} 条</small>
    </div>
    <div class="mention-toolbar">
      <button class="mention-senders-toggle" type="button" :aria-expanded="!sendersCollapsed" @click="sendersCollapsed=!sendersCollapsed">
        <span>发送人 · {{ sendersCollapsed ? '展开' : '收起' }}</span><span v-if="senderNames.length">（已选 {{ senderNames.length }} 人）</span>
      </button>
      <div v-if="personal" class="mention-sort" role="group" aria-label="@我排序">
        <button type="button" :aria-pressed="bySession" @click="emit('sort', 'session_desc')">按会话</button>
        <button type="button" :aria-pressed="timeSort" @click="emit('sort', 'time_desc')">按时间</button>
      </div>
    </div>
    <div v-if="bySession" class="mention-history-range" role="group" aria-label="按会话加载范围">
      <button v-for="range in mentionHistoryRanges" :key="range.value" type="button"
        :aria-pressed="historyRange === range.value" :title="range.title" @click="historyRange = range.value">
        {{ range.label }}
      </button>
    </div>
    <div v-show="!sendersCollapsed" class="mention-sender-search">
      <el-input v-model="senderKeyword" clearable placeholder="搜索 @我的人" aria-label="搜索提及我的发送人" @keyup.enter="applySenderSearch" />
      <el-button @click="applySenderSearch">查询</el-button>
      <el-button @click="resetRememberedFilters(); applySenderSearch()">重置</el-button>
    </div>
    <div v-show="!sendersCollapsed" class="mention-senders" aria-label="按提及发送人筛选（可多选）">
      <button type="button" :class="{'is-active':!senderNames.length}" :aria-pressed="!senderNames.length" @click="chooseSender('')">全部</button>
      <button v-for="sender in visibleSenders" :key="sender.name" type="button" :class="{'is-active':senderNames.includes(sender.name)}"
        :aria-pressed="senderNames.includes(sender.name)" @click="chooseSender(sender.name)">
        {{ sender.name }} <b v-if="sender.unread">{{ sender.unread }}</b><small v-else>{{ sender.count }}</small>
      </button>
    </div>
    <p v-if="error" class="chat-mention-inbox__error" role="alert">{{ error }} <el-button link @click="reload">重试</el-button></p>
    <div v-if="loading && !items.length" class="chat-mention-inbox__status" role="status">正在加载提及消息…</div>
    <el-empty v-else-if="!items.length && !error" :description="emptyText" :image-size="48" />
    <div v-for="group in messageGroups" :key="group[0].messageId" class="mention-group" role="group" :aria-label="group[0].title">
      <button v-for="(item, index) in group" :key="item.messageId" type="button" class="chat-mention-inbox__message"
        :class="{ 'is-active': selectedMessageId === item.messageId, 'is-unread': item.unread === true }"
        :title="`${item.title} · ${item.senderName}：${screenshotPreview(item.preview)}`" @click="select(item)">
        <span class="chat-mention-inbox__avatar" aria-hidden="true">{{ chatAvatarText(item.senderName) }}</span>
        <span class="chat-mention-inbox__content">
          <span v-if="index === 0" class="chat-mention-inbox__title" :class="{ 'has-unread-mention': mentionGroupHasUnread(group) }">
            <strong>{{ item.title }}</strong>
            <time :title="formatBusinessDateTime(item.createdAt)">{{ chatDateLabel(item.createdAt) }}</time>
          </span>
          <span class="chat-mention-inbox__sender">
            <span>{{ item.senderName }}</span><b v-if="item.unread">未读</b>
            <time v-if="index > 0" :title="formatBusinessDateTime(item.createdAt)">{{ chatDateLabel(item.createdAt) }}</time>
          </span>
          <span class="chat-mention-inbox__preview"><mark :class="{ 'is-broadcast': item.mentionAll }">{{ item.mentionAll ? '@所有人' : '[@我]' }}</mark> {{ screenshotPreview(item.preview) }}</span>
          <small v-if="index === group.length - 1" class="chat-mention-inbox__source">{{ ({annotation:'标注项目群',translation:'笔译项目群',discussion:'讨论会话',direct:'私聊'})[item.projectType] || '会话' }}<template v-if="item.subtitle"> · {{ item.subtitle }}</template></small>
        </span>
      </button>
    </div>
    <div v-if="hasMore" class="chat-mention-inbox__status"><el-button link type="primary" :loading="loading" @click="loadMore">加载更多</el-button></div>
    <div v-else-if="bySession && nextRange && !error && (!loading || items.length)" class="chat-mention-inbox__status">
      <el-button link type="primary" :loading="loading" @click="historyRange = nextRange.value">继续加载{{ nextRange.more }}</el-button>
    </div>
  </div>
</template>

<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("components/chat/ChatMentionInbox.vue")


import {chatRequest} from '@/api/projectChat'
import {matchesSearchFields} from '@/utils/searchMatching'
import { screenshotPreview } from '@/utils/screenshotReferences'
import { computed, onBeforeUnmount, ref, toRef, watch } from 'vue'
import { groupConsecutiveMentions, mentionGroupHasUnread, mentionHistoryRanges, mentionSortOptions } from '@/utils/chatMentionSort'
import { useChatMentions } from '@/composables/useChatMentions'
import { chatAvatarText, chatDateLabel } from '@/utils/chatLayout'
import { formatBusinessDateTime } from '@/utils/dateTime'

const props = defineProps({ keyword: { type: String, default: '' }, active: { type: Boolean, default: true }, filters: { type: Object, default: () => ({}) } })
const emit = defineEmits(['locate', 'total', 'sort'])
const personal = computed(() => props.filters.mentionKind === 'personal')
const bySession = computed(() => personal.value && props.filters.sort === 'session_desc')
const historyRange = ref('today')
const nextRange = computed(() => mentionHistoryRanges[mentionHistoryRanges.findIndex(range => range.value === historyRange.value) + 1])
watch(bySession, enabled => { if (!enabled) historyRange.value = 'today' })
const timeSort = computed(() => (props.filters.sort || 'time_desc').startsWith('time_'))
const selectedMessageId = ref(''),senderNames=ref([]),sendersCollapsed=ref(true),pendingSenderJump=ref('')
const senderKeyword=ref(''),appliedSenderKeyword=ref('');
useFilterSession("components/chat/ChatMentionInbox.vue", { senderKeyword })
let senderSearchTimer
const visibleSenders=computed(()=>senders.value.filter(sender=>matchesSearchFields([sender.name,sender.username],appliedSenderKeyword.value)))
function applySenderSearch(){clearTimeout(senderSearchTimer);appliedSenderKeyword.value=senderKeyword.value}
watch(senderKeyword,value=>{clearTimeout(senderSearchTimer);if(!value.trim())applySenderSearch();else senderSearchTimer=setTimeout(applySenderSearch,400)})
onBeforeUnmount(()=>clearTimeout(senderSearchTimer))
const sortLabel = computed(() => mentionSortOptions.find(option => option.value === (props.filters.sort || 'time_desc'))?.label)
const emptyText = computed(() => {
  if (bySession.value && historyRange.value !== 'all') {
    return historyRange.value === 'today' ? '今天暂无符合条件的提及' : '该时间范围内暂无符合条件的提及'
  }
  if (props.keyword) return '没有匹配的提及消息'
  if (senderNames.value.length) return '该用户暂无符合条件的提及消息'
  return props.filters.mentionKind === 'all' ? '暂无 @所有人 的消息' : '暂无提及我的消息'
})
const senderFilters = computed(() => ({
  ...props.filters, senderNames: senderNames.value, includeSenders: !sendersCollapsed.value,
  historyRange: bySession.value ? historyRange.value : undefined,
}))
useFilterSession("components/chat/ChatMentionInbox.vue", { senderFilters })

const { items, total, senders, loading, error, hasMore, reload, loadMore } = useChatMentions(toRef(props, 'keyword'), toRef(props, 'active'), senderFilters)
const messageGroups = computed(() => groupConsecutiveMentions(items.value, personal.value))
function chooseSender(name){senderJumpVersion++;selectedMessageId.value='';const next=!name?[]:senderNames.value.includes(name)?senderNames.value.filter(value=>value!==name):[...senderNames.value,name];pendingSenderJump.value=next.includes(name)?name:'';senderNames.value=next}
watch([items,loading],()=>{if(!pendingSenderJump.value||loading.value)return;const name=pendingSenderJump.value;pendingSenderJump.value='';const unread=items.value.find(item=>item.unread&&item.senderName===name);if(unread)select(unread);else locateUnreadSender(name)},{flush:'post'})
let senderJumpVersion=0
async function locateUnreadSender(name) {
  const version = ++senderJumpVersion
  const user = localStorage.getItem('user_id')
  const f = senderFilters.value
  try {
    const result = await chatRequest('mentions', { params: {
      keyword: props.keyword, project_type: f.projectType, project_status: f.projectStatus, project_id: f.projectId,
      mention_kind: f.mentionKind, sender_names: JSON.stringify([name]), sender_id: f.senderId,
      // 按会话时首条可能已读，补查跳转目标仍需未读优先。
      history_range: f.historyRange, sort: bySession.value ? 'time_desc' : f.sort, limit: 1,
    } })
    if (version === senderJumpVersion && user === localStorage.getItem('user_id') &&
        senderNames.value.includes(name) && result.items?.[0]?.unread) select(result.items[0])
  } catch { /* 保留筛选结果，常规查询继续显示读取错误。 */ }
}
onBeforeUnmount(()=>senderJumpVersion++)
watch(total, value => emit('total', value), { immediate: true })
watch([() => props.keyword, () => props.filters, () => props.active, historyRange], () => {
  selectedMessageId.value = ''
  pendingSenderJump.value = ''
  senderJumpVersion++
})
function select(item) { selectedMessageId.value = item.messageId; emit('locate', item) }
</script>

<style scoped>
.chat-mention-inbox{padding:0 6px 8px;min-width:0;container-type:inline-size}
.mention-toolbar{display:flex;align-items:center;justify-content:space-between;gap:4px;padding:0 6px 5px 0}
.mention-sort{display:flex;flex:none;gap:2px;padding:2px;border-radius:7px;background:#edf2f8;margin-left:auto}
.mention-sort button{padding:4px 8px;border:0;border-radius:5px;background:transparent;color:#526781;font:inherit;font-size:12px;cursor:pointer}
.mention-sort button:hover{background:#e0e9f5}
.mention-sort button[aria-pressed="true"]{color:white;background:#334155}
.mention-history-range{display:flex;flex-wrap:wrap;gap:3px;margin:0 0 6px}
.mention-history-range button{flex:1 0 auto;min-height:26px;padding:3px 4px;border:1px solid transparent;border-radius:5px;background:transparent;color:#526781;font:inherit;font-size:12px;cursor:pointer}
.mention-history-range button:hover{background:#edf2f8}
.mention-history-range button[aria-pressed="true"]{background:#e4effc;border-color:#bdd3ee;color:#244b76;font-weight:600}
.mention-history-range button:focus-visible{outline:2px solid #5479be;outline-offset:1px}
@container (max-width:215px){
  .mention-toolbar{padding-right:0;flex-wrap:wrap}
  .mention-sort button{padding-inline:5px}
}
.mention-group{margin-bottom:4px}
.mention-group .chat-mention-inbox__message + .chat-mention-inbox__message{border-top-color:#edf2f8}
.mention-sender-search{display:flex;gap:6px;padding:0 6px 8px}
.mention-senders-toggle{display:flex;flex-wrap:wrap;align-items:center;border:0;background:transparent;color:#334155;cursor:pointer;padding:6px;font:inherit;font-size:12px}.mention-senders{display:flex;flex-wrap:wrap;gap:6px;padding:0 6px 8px;position:relative;z-index:1}.mention-senders button{display:inline-flex;align-items:center;gap:5px;min-height:32px;padding:4px 10px;border:1px solid #dce5f1;border-radius:18px;background:white;color:#526781;font:inherit;cursor:pointer;touch-action:manipulation}.mention-senders button.is-active{background:#334155;color:white;border-color:#334155}.mention-senders button:focus-visible{outline:2px solid #5479be;outline-offset:2px}.mention-senders b{background:#dc2626;color:white;border-radius:10px;padding:0 5px;font-size:12px}.mention-senders small{font-size:12px;opacity:.7}
.chat-mention-inbox__heading{display:flex;justify-content:space-between;padding:8px 6px 6px;color:#94a3b8;font-size:12px}
.chat-mention-inbox__message{display:flex;gap:10px;width:100%;box-sizing:border-box;padding:10px 8px;border:1px solid transparent;border-radius:8px;background:transparent;color:#334155;text-align:left;cursor:pointer;font:inherit;transition:background-color .12s ease,border-color .12s ease}
.chat-mention-inbox__message:hover{background:#eff3f8;border-color:#dde5ef}
.chat-mention-inbox__message.is-active{background:#e7eef6;border-color:#c6d4e5}
.chat-mention-inbox__message:focus-visible{outline:2px solid #334155;outline-offset:-2px}
.chat-mention-inbox__avatar{display:grid;place-items:center;flex:none;width:36px;height:36px;border-radius:10px;background:#e4ebf4;color:#334155;border:1px solid #d7e1ee;font-size:14px;font-weight:600}
.chat-mention-inbox__content{display:flex;flex:1;min-width:0;flex-direction:column;gap:5px}
.chat-mention-inbox__title{display:flex;align-items:center;gap:6px}
.chat-mention-inbox__title strong{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:600;color:#334155}
.chat-mention-inbox__title.has-unread-mention strong{color:#b91c1c}
.chat-mention-inbox__content time{margin-left:auto;flex:none;font-size:10.5px;color:#94a3b8;font-variant-numeric:tabular-nums}
.chat-mention-inbox__sender{display:flex;align-items:center;gap:6px;font-size:11px;color:#64748b}
.chat-mention-inbox__sender > span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chat-mention-inbox__sender b{flex:none;color:#dc2626;font-size:10px;font-weight:500}
.chat-mention-inbox__preview{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;font-size:12px;line-height:1.6}
.chat-mention-inbox__preview mark{border-radius:3px;background:#fef3c7;color:#92400e;padding:0 3px;font-weight:400}
.chat-mention-inbox__message.is-unread .chat-mention-inbox__preview mark{background:transparent;color:#dc2626;padding:0;font-weight:700}
.chat-mention-inbox__preview mark.is-broadcast{background:#e8f2fc;color:#334155}
.chat-mention-inbox__source{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#94a3b8;font-size:10px}
.chat-mention-inbox__status{padding:16px;text-align:center;color:#94a3b8;font-size:12px}
.chat-mention-inbox__error{padding:8px;color:#b91c1c;font-size:12px}
</style>
