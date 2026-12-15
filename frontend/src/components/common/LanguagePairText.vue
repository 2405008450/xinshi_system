<template>
  <el-popover v-if="directions.length" title="全部翻译方向" trigger="click" placement="bottom-start" :width="320" popper-style="max-width: calc(100vw - 32px)">
    <template #reference>
      <button type="button" class="language-pair-text" :aria-label="`点击查看全部${directions.length}个翻译方向`" @click.stop>
        <span class="language-pair-text__primary" :class="{'is-full':fullPrimary}">{{ fullPrimary ? directions[0] : summary.primary }}</span>
        <small v-if="summary.extraCount" class="language-pair-text__count">+{{ summary.extraCount }}</small>
      </button>
    </template>
    <ul class="language-pair-text__details"><li v-for="(direction, index) in directions" :key="index">{{ direction }}</li></ul>
  </el-popover>
  <span v-else>-</span>
</template>

<script setup>
import { computed } from 'vue'
import { getLanguagePairSummary, splitLanguagePairs } from '@/utils/languagePair'

const props = defineProps({
  fullPrimary: Boolean,
  value: { type: String, default: '' }
})

const summary = computed(() => getLanguagePairSummary(props.value))
const directions = computed(() => splitLanguagePairs(props.value))
</script>

<style scoped>
.language-pair-text {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 5px;
  white-space: nowrap;
  max-width: 100%;
  border: 0;
  padding: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.language-pair-text:focus-visible { outline: 2px solid var(--el-color-primary); outline-offset: 2px; }
.language-pair-text__details { margin: 0; padding-left: 20px; max-height: min(360px, calc(100vh - 160px)); overflow-y: auto; overflow-wrap: anywhere; }

.language-pair-text__primary {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.language-pair-text__primary.is-full { white-space: normal; overflow-wrap: anywhere; }

.language-pair-text__count {
  flex-shrink: 0;
  padding: 0 5px;
  border-radius: 8px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-size: 12px;
  line-height: 18px;
}
</style>
