<template>
  <details v-if="projects?.length" class="missing-prices" @click.stop>
    <summary>{{ projects.length }} 个项目缺少金额，点击查看</summary>
    <div>已填小计不含以下项目，补齐前自动匹配记为进度款。</div>
    <ol>
      <li v-for="item in projects" :key="item.id">{{ item.order_no }} · {{ item.project_name || '未填写项目名称' }}</li>
    </ol>
  </details>
</template>
<script setup>
defineProps({ projects: Array })
</script>
<style scoped>
.missing-prices { margin: 4px 0; white-space: normal; overflow-wrap: anywhere; }
summary { cursor: pointer; color: var(--el-color-danger); font-weight: 600; }
ol { padding-left: 22px; margin: 4px 0; max-height: 200px; overflow-y: auto; }
</style>
