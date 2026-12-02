<template>
 <div class="release-notice-content">
  <p v-if="notice?.text" class="release-notice-text">{{ notice.text }}</p>
  <ScreenshotText v-if="notice?.image?.startsWith('screenshot://')" :text="'![截图]('+notice.image+')'" />
  <el-image v-else-if="notice?.image" class="release-notice-image" :src="notice.image" :preview-src-list="[notice.image]" preview-teleported fit="contain"><template #error><span>提示截图加载失败，请在口译设置中重新选择。</span></template></el-image>
 </div>
</template>
<script setup>
import ScreenshotText from '@/components/common/ScreenshotText.vue'
defineProps({notice:Object})
</script>
<style scoped>
.release-notice-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8;margin:0 0 16px;font-size:16px;color:var(--el-text-color-primary)}
.release-notice-image{width:100%;max-height:440px}
.release-notice-content :deep(.screenshot-text--with-images){display:block;width:100%}
.release-notice-content :deep(.screenshot-preview){display:block;width:100%;max-width:100%}
.release-notice-content :deep(.screenshot-preview .el-image){width:100%;max-width:100%;height:auto;max-height:440px}
.release-notice-content :deep(.screenshot-preview .el-image__inner){height:auto;max-height:440px}
</style>
