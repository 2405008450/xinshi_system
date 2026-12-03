<template>
  <div class="annotation-workspace" :class="{ 'annotation-workspace--focus': focusMode && activeSection === 'accounts', 'annotation-workspace--projects': activeSection === 'projects' }">
    <el-card v-show="!(focusMode && activeSection === 'accounts')" class="workspace-navigation" shadow="never">
      <el-tabs :model-value="activeSection" :before-leave="handleSectionChange">
        <el-tab-pane v-if="canViewProjects" label="标注项目管理" name="projects" />
        <el-tab-pane v-if="canViewProjects" label="项目安排" name="arrangements" />
        <el-tab-pane v-if="canViewProjects" label="项目对比" name="comparisons" />
        <el-tab-pane v-if="canViewAccounts" label="标注员账号" name="accounts" />
        <el-tab-pane v-if="canViewProjects" label="试标流程" name="trials" />
        <el-tab-pane v-if="canViewProjects" label="标注流程" name="workflow" />
        <el-tab-pane v-if="canViewProjects" label="标注须知" name="notices" />
        <el-tab-pane v-if="canViewProjects" label="小语种转写报告" name="transcription-report" />
      </el-tabs>
    </el-card>

    <component :is="activeComponent" @focus-mode-change="handleFocusModeChange" />
  </div>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'

import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { hasPermission } from '../../utils/permission'

const route = useRoute()
const router = useRouter()
const activeSection = ref('projects')
useFilterSession("views/project/AnnotationWorkspace.vue", { activeSection })

const focusMode = ref(false)
const canViewProjects = computed(() => hasPermission('projects:read'))
const canViewAccounts = computed(() => hasPermission(['annotation_accounts:read', 'annotation_accounts:write']))
const availableSections = computed(() => new Set([
  ...(canViewProjects.value ? ['projects', 'arrangements', 'comparisons', 'trials', 'workflow', 'notices', 'transcription-report'] : []),
  ...(canViewAccounts.value ? ['accounts'] : []),
]))
const defaultSection = () => canViewProjects.value ? 'projects' : 'accounts'

const componentMap = {
  projects: defineAsyncComponent(() => import('./AnnotationProjects.vue')),
  arrangements: defineAsyncComponent(() => import('./AnnotationArrangementOverview.vue')),
  comparisons: defineAsyncComponent(() => import('./AnnotationComparisons.vue')),
  accounts: defineAsyncComponent(() => import('./AnnotationAccounts.vue')),
  trials: defineAsyncComponent(() => import('./AnnotationTrials.vue')),
  workflow: defineAsyncComponent(() => import('./AnnotationWorkflow.vue')),
  notices: defineAsyncComponent(() => import('./AnnotationNotices.vue')),
  'transcription-report': defineAsyncComponent(() => import('./AnnotationTranscriptionReport.vue')),
}

const activeComponent = computed(() => componentMap[activeSection.value])

watch(
  () => route.query.section,
  (section) => {
    activeSection.value = availableSections.value.has(section) ? section : defaultSection()
    if (activeSection.value !== 'accounts') focusMode.value = false
  },
  { immediate: true },
)

const handleSectionChange = async (section) => {
  if (section !== 'accounts') focusMode.value = false
  const nextQuery = section === 'projects' ? {} : { section }
  await router.replace({ name: 'AnnotationProjectDetails', query: nextQuery })
  return activeSection.value === section
}

const handleFocusModeChange = (value) => {
  focusMode.value = Boolean(value)
}
</script>

<style scoped>
.annotation-workspace {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.annotation-workspace--projects {
  height: 100%;
  min-height: 0;
}

.workspace-navigation {
  flex: none;
  border-color: var(--color-border);
  border-radius: var(--radius-lg);
}

.annotation-workspace--focus {
  gap: 0;
}

.workspace-navigation :deep(.el-card__body) {
  padding: 0 20px;
}

.workspace-navigation :deep(.el-tabs__header) {
  margin: 0;
}

/* 页签只承担导航，隐藏空内容区，避免额外留白和滚动条。 */
.workspace-navigation :deep(.el-tabs__content) {
  display: none;
}

.workspace-navigation :deep(.el-tabs__nav-wrap::after) {
  height: 1px;
}

.workspace-navigation :deep(.el-tabs__item) {
  height: 36px;
  font-size: 15px;
}

@media (max-width: 768px) {
  .annotation-workspace--projects {
    height: auto;
    min-height: 0;
  }

  .workspace-navigation :deep(.el-card__body) {
    padding: 0 8px;
  }

  .workspace-navigation :deep(.el-tabs__item) {
    padding: 0 12px;
    font-size: 14px;
  }

  /* 其余页签沿用桌面表格：取消粘性固定列，让表格在自身容器内整体横向滑动。 */
  .annotation-workspace :deep(.el-table-fixed-column--left),
  .annotation-workspace :deep(.el-table-fixed-column--right) {
    position: static !important;
    z-index: auto !important;
    left: auto !important;
    right: auto !important;
  }

  .annotation-workspace :deep(.el-card:not(.workspace-navigation) > .el-card__header) {
    padding: 8px 10px;
  }

  .annotation-workspace :deep(.el-card:not(.workspace-navigation) > .el-card__body) {
    padding: 10px;
  }

  .annotation-workspace :deep(:is(.search-bar, .filters, .search-area) > :is(.el-select, .el-input, .el-date-editor)) {
    flex: 1 1 140px;
    width: auto !important;
    min-width: 0;
    max-width: 100%;
  }

  .annotation-workspace :deep(.el-pagination) {
    flex-wrap: wrap;
    justify-content: center;
    gap: 6px;
  }

  .annotation-workspace :deep(.el-pagination__sizes),
  .annotation-workspace :deep(.el-pagination__jump) {
    display: none;
  }
}
</style>
