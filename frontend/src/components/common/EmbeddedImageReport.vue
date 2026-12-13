<template>
  <div v-if="report" class="image-report" role="status">
    <strong>内嵌图片 {{ report.items.length }} 张</strong>
    <span v-if="report.scanned"> · 扫描页已按整页计入，未重复加字</span>
    <span v-else-if="report.mode === 'detect'"> · 未逐图识别，勾选 OCR 后重新提取可查看字数</span>
    <span v-else> · 正文 {{ report.base_words }} 字 · 图片识别 {{ recognized }} 字
      {{ report.mode === 'include' ? '，计入 ' + report.added_words + ' 字' : '，未计入工作量' }}</span>
    <div v-if="report.error">{{ report.error }}</div>
    <div v-if="report.mode !== 'detect' || report.scanned" class="image-items">
      <span v-for="(item,index) in report.items" :key="index">
        图 {{ index + 1 }}{{ item.page ? '（第 ' + item.page + ' 页）' : '' }}：
        {{ item.words == null ? labels[item.status] : item.words + ' 字' }}
        <template v-if="item.status === 'empty'">（未识别到文字，请核对）</template>
        <template v-if="item.duplicate_words">（与文字层重复 {{ item.duplicate_words }} 字）</template>
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ report: Object })
const labels = { pending: '未识别', failed: '识别失败，请核对', scanned: '按整页统计' }
const recognized = computed(() => props.report.items.reduce((sum, item) => sum + (item.words ?? 0), 0))
</script>

<style scoped>
.image-report { width: 100%; line-height: 1.6; font-size: 13px; color: var(--el-text-color-regular); white-space: normal }
.image-report strong { color: var(--el-color-primary) }
.image-items { display: flex; flex-wrap: wrap; gap: 2px 16px; max-height: 132px; overflow-y: auto }
</style>
