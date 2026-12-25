<template>
  <section class="chat-request-notifications" aria-label="会话业务通知">
    <header><div><h3>通知</h3><CollapsibleHint><p>进账核对、工作报告补填提醒、会议安排、会议回执、总结同步、资源需求、取消通知及回执。点击补填提醒可打开对应日期的工作报告。</p></CollapsibleHint></div><el-button :loading="feed.loading.value" @click="feed.pageChanged()">刷新</el-button></header>
    <NotificationQueryFilters :feed="feed" />
    <el-alert v-if="feed.error.value" :title="feed.error.value" type="error" :closable="false" />
    <div class="chat-request-notifications__list" v-loading="feed.loading.value">
      <el-empty v-if="!feed.loading.value && !feed.items.value.length && !feed.error.value" description="暂无符合条件的通知" :image-size="64" />
      <article v-for="item in feed.items.value" :key="item.id" class="chat-request-notifications__item" :class="{'is-unread':!item.is_read}">
        <button type="button" class="chat-request-notifications__content" @click="open(item)">
        <strong><i v-if="!item.is_read" aria-label="未读" /><span v-if="item.notification_type?.startsWith('meeting_')" class="meeting-notification-character">会</span>{{ item.title }}</strong><p>{{ item.content }}</p><time>{{ formatTime(item.created_at) }}</time>
        </button>
        <el-button v-if="item.can_open_resource_request && hasPermission('projects:write')" type="primary" plain class="chat-request-notifications__entry" @click="editRequest(item)">资源需求</el-button>
      </article>
    </div>
    <el-pagination v-model:current-page="feed.page.value" v-model:page-size="feed.pageSize.value" :page-sizes="[10, 20, 50]" :total="feed.total.value" layout="total,sizes,prev,pager,next,jumper" class="chat-request-notifications__pagination" @current-change="feed.pageChanged" @size-change="feed.pageSizeChanged" />
    <el-config-provider :z-index="10000">
      <DraggableFormDialog v-if="incomingId" model-value title="进账核对" append-to-body destroy-on-close
        width="min(1240px, calc(100vw - 32px))" top="5vh" class="assigned-incoming-dialog" @update:model-value="incomingId=''">
        <el-tabs model-value="summary"><el-tab-pane label="核对汇总" name="summary">
          <IncomingAssignments :notice-id="incomingId"/>
        </el-tab-pane></el-tabs>
        <template #footer><el-button @click="incomingId=''">关闭</el-button></template>
      </DraggableFormDialog>
      <ResourceRequestDispatchDialog v-if="batchId" :batch-id="batchId" @close="batchId=''" /><ResourceRequestEditor v-if="requestSource" editor-only :source-request="requestSource" @editor-closed="requestSource=null" /></el-config-provider>
  </section>
</template>
<script setup>
import api from '@/api'
import {openFinanceThread} from '@/utils/financeThreads'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { defineAsyncComponent, ref } from 'vue'
import NotificationQueryFilters from '@/components/common/NotificationQueryFilters.vue'
import { hasPermission } from '@/utils/permission'
import { ElMessage } from 'element-plus'
import { formatBusinessDateTime as formatTime } from '@/utils/dateTime'
import {useRouter} from 'vue-router'
const router=useRouter()
const emit = defineEmits(['navigate'])
const ResourceRequestDispatchDialog = defineAsyncComponent(() => import('@/views/resource/components/ResourceRequestDispatchDialog.vue'))
const props = defineProps({ feed: { type: Object, required: true } })
const ResourceRequestEditor = defineAsyncComponent(() => import('@/views/resource/ResourceRequests.vue'))
const requestSource = ref(null)
const IncomingAssignments=defineAsyncComponent(()=>import('@/components/common/IncomingAssignments.vue'))
const incomingId=ref('')
const batchId = ref('')
async function editRequest(item) {
  if (!item.can_open_resource_request || !hasPermission('projects:write') || requestSource.value) return
  try { await props.feed.read(item); requestSource.value = { dispatchBatchId: String(item.related_entity_id) } }
  catch (e) { ElMessage.error(e.detail || e.message || '打开资源需求失败') }
}
let openVersion = 0
async function open(item) {
  const version = ++openVersion
  if(item.notification_type==='incoming_thread'){
    try{
      const result=await api.get('/incoming-threads/locate/'+item.related_entity_id)
      if(version !== openVersion)return
      await openFinanceThread(result,String(item.id))
      await props.feed.read(item)
    }catch(e){ElMessage.error(e.detail||'打开进账子会话失败')}
    return
  }
  if(item.notification_type==='incoming_review'){
    incomingId.value=String(item.id)
    try{await props.feed.read(item)}catch{ElMessage.warning('标记已读失败，请稍后重试')}
    return
  }
  if (item.notification_type === 'dispatch_paid') { await props.feed.read(item); return }
  if (item.notification_type === 'work_report_reminder') {
    try {
      const reportDate = item.title.match(/\d{4}-\d{2}-\d{2}$/)?.[0]
      await props.feed.read(item)
      await router.push({ path: '/workbench', query: { section: 'daily-report', reportDate } })
      emit('navigate')
    } catch (e) { ElMessage.error(e.detail || '打开工作报告失败') }
    return
  }
  if (!item.related_entity_id) return
  try { await props.feed.read(item);if(item.notification_type?.startsWith('meeting_')){if(item.notification_type==='meeting_task')await router.push({path:'/workbench',query:{section:'my-tasks'}});else window.dispatchEvent(new CustomEvent('meeting-open',{detail:{meetingId:String(item.related_entity_id)}}));window.dispatchEvent(new Event('meetings-changed'));return}if(item.notification_type==='chat_summary'){window.dispatchEvent(new CustomEvent('chat-open-summary',{detail:{issueId:item.related_entity_id}}));return} batchId.value = String(item.related_entity_id) }
  catch (e) { ElMessage.error(e.detail || e.message || '打开通知失败') }
}
</script>
<style>
.assigned-incoming-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.assigned-incoming-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.assigned-incoming-dialog>.el-dialog__header,.assigned-incoming-dialog>.el-dialog__footer{flex:none}
</style>
<style scoped>
.chat-request-notifications{display:flex;flex-direction:column;height:100%;min-height:0;background:white;padding:18px;box-sizing:border-box}
header{display:flex;gap:12px;align-items:flex-start;justify-content:space-between;flex:none}h3{margin:0 0 8px}header p{margin:0 0 16px;color:#64748b;font-size:12px;line-height:1.7}
.chat-request-notifications__list{flex:1;min-height:0;overflow-y:auto}.chat-request-notifications__item{display:block;width:100%;box-sizing:border-box;padding:14px;margin-bottom:10px;text-align:left;border:1px solid #e2e8f0;border-radius:8px;background:white;color:#334155;cursor:pointer}.chat-request-notifications__item.is-unread{background:#f1f6ff;border-color:#b9cef1}.chat-request-notifications__item strong{line-height:1.7;overflow-wrap:anywhere}.chat-request-notifications__item p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7;font-size:13px}.chat-request-notifications__item time{font-size:12px;color:#64748b}.chat-request-notifications__item i{display:inline-block;width:7px;height:7px;background:#dc2626;border-radius:50%;margin-right:8px}
.chat-request-notifications__filters{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;flex:none;padding:10px 12px;margin-bottom:12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px}
.chat-request-notifications__filters :deep(.el-form-item){margin:0}.notification-keyword{flex:1 1 300px}.notification-keyword :deep(.el-form-item__content){flex:1}.chat-request-notifications__filters :deep(.el-select){width:160px}
.chat-request-notifications__pagination{flex:none;max-width:100%;overflow-x:auto;padding-top:10px}
</style>

<style scoped>
.chat-request-notifications__item{display:flex;align-items:center;gap:16px;cursor:default}.chat-request-notifications__content{flex:1;min-width:0;text-align:left;border:0;padding:0;background:transparent;color:inherit;font:inherit;cursor:pointer}.chat-request-notifications__entry{flex:none}.chat-request-notifications__content:focus-visible{outline:2px solid #93c5fd;outline-offset:4px}
@media(max-width:600px){.chat-request-notifications__item{flex-wrap:wrap}.chat-request-notifications__content{flex-basis:100%}.chat-request-notifications__entry{margin-left:auto}}
</style>

<style scoped>.meeting-notification-character{display:inline-block;color:#dc2626;border:1px solid #fecaca;background:#fff1f2;border-radius:4px;padding:1px 5px;margin-right:6px;font-weight:700}</style>
