<template>
  <div class="technology-management">
    <RouteSectionNavigation :items="navigation" label="技术管理二级导航" />
    <router-view />
  </div>
</template>

<script setup>
import RouteSectionNavigation from '@/components/common/RouteSectionNavigation.vue'

const navigation = [
  { path: '/technology-management/development', label: '技术开发' },
  { path: '/technology-management/models-agents', label: '模型与Agent' },
  { path: '/technology-management/other-research', label: '其他研究与测试' },
  { path: '/technology-management/ai-usage', label: 'AI 订阅与用量' },
  { path: '/technology-management/notices', label: '开发须知' }
]
</script>

<style scoped>
.technology-management {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
</style>
