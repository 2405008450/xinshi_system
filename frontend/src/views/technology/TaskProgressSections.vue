<template>
  <div class="task-progress-heading"><strong>{{ task.task_no }} · {{ task.name }}</strong><p v-if="task.research?.subject_name && task.research.category !== 'other'">{{ task.research.subject_name }}<template v-if="task.research.parameters"> · {{ task.research.parameters }}</template></p></div>
  <slot name="task-selector" />
  <el-collapse v-model="sections" class="task-progress-sections">
    <el-collapse-item name="task" title="具体任务">
      <div class="task-progress-description"><ChatSavedContent v-if="task.content" :text="task.content" :sources="task.chat_sources || []" /><span v-else>-</span></div>
      <slot name="task-details" />
    </el-collapse-item>
    <el-collapse-item name="progress" title="任务进度">
      <TechnicalTaskFiles :task-id="task.id" :count="task.file_count || 0" @count-change="count => $emit('files-changed', { id:task.id, count })" />
      <el-progress :percentage="task.progress || 0" class="task-progress-summary" />
      <el-collapse v-model="progressSections" class="task-progress-subsections">
        <el-collapse-item name="update" title="进度更新"><slot name="update" /></el-collapse-item>
        <el-collapse-item name="history" :title="`更新情况（${task.progress_history?.length || 0}）`">
          <el-empty v-if="!task.progress_history?.length" description="暂无更新记录" :image-size="60" />
          <el-timeline v-else class="task-progress-timeline">
            <el-timeline-item v-for="record in task.progress_history" :key="record.id" :timestamp="formatTime(record.created_at)" placement="top" :type="record.percentage < record.previous_percentage ? 'warning' : 'primary'">
              <article class="task-progress-update-card">
                <header><strong>{{ record.previous_percentage }}% → {{ record.percentage }}%</strong><span>{{ record.author_name || '-' }}</span></header>
                <ChatSavedContent v-if="record.content" :text="record.content" :sources="record.chat_sources || []" /><p v-else>未填写具体进度</p>
                <p v-if="record.reason" class="task-progress-update-reason">修改原因：{{ record.reason }}</p>
              </article>
            </el-timeline-item>
          </el-timeline>
        </el-collapse-item>
      </el-collapse>
    </el-collapse-item>
  </el-collapse>
</template>
<script setup>
import { nextTick, ref } from 'vue'
import ChatSavedContent from '@/components/chat/ChatSavedContent.vue'
import TechnicalTaskFiles from '@/components/common/TechnicalTaskFiles.vue'
import { formatBusinessDateTimeMinute as formatTime } from '@/utils/dateTime'
defineProps({ task: { type: Object, required: true } })
defineEmits(['files-changed'])
const sections = ref(['task']), progressSections = ref(['update'])
async function openUpdate() {
  if (!sections.value.includes('progress')) sections.value.push('progress')
  if (!progressSections.value.includes('update')) progressSections.value.push('update')
  await nextTick()
}
defineExpose({ openUpdate })
</script>
<style scoped>
.task-progress-heading{white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 16px}.task-progress-heading p{margin:6px 0 0;color:var(--el-text-color-secondary)}
.task-progress-sections :deep(.el-collapse-item__header){font-weight:700}
.task-progress-description{white-space:pre-wrap;overflow-wrap:anywhere;max-height:40vh;overflow-y:auto;padding:8px 0}
.task-progress-summary{margin:8px 0 16px}.task-progress-subsections{border:0}
.task-progress-timeline{margin:14px 0 0;padding-left:8px}
.task-progress-update-card{border:1px solid var(--el-border-color);border-radius:8px;padding:12px;background:var(--el-bg-color);overflow-wrap:anywhere;white-space:pre-wrap}
.task-progress-update-card header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px}
.task-progress-update-card header span{color:var(--el-text-color-secondary);font-size:12px}.task-progress-update-card p{margin:8px 0 0}.task-progress-update-reason{color:var(--el-text-color-secondary)}
.task-progress-sections :deep(.progress-entry-row){display:grid;grid-template-columns:minmax(0,4fr) minmax(0,1fr);gap:16px;align-items:start}
.task-progress-sections :deep(.progress-entry-row>.el-form-item){min-width:0}
@media(max-width:680px){.task-progress-sections :deep(.progress-entry-row){grid-template-columns:minmax(0,1fr)}}
</style>
