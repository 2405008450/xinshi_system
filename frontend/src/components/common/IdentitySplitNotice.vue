<template>
  <span v-if="split" class="identity-split-notice" role="status">
    <strong>{{ certificate.category }}页留在本单</strong>
    <span>保存后将以下 {{ split.groups.length }} 类证件分别生成下级子订单，所列页面从本单扣除。</span>
    <span v-for="group in split.groups" :key="group.category">
      {{ group.category }} · 第 {{ pageLabel(group.pages) }} 页（{{ group.pages.length }} 页）
    </span>
    <span v-if="split.groups.some(group => group.category === '银行流水')">银行流水请在生成的子订单中选择版本。</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { identitySplit } from '@/utils/translationCertificate'
import { pageLabel } from '@/utils/pageSplitCertificates'

const props = defineProps({ certificate:Object })
const split = computed(() => identitySplit(props.certificate))
</script>

<style scoped>
.identity-split-notice {
  display: grid;
  gap: 3px;
  margin-top: 5px;
  border-left: 2px solid var(--el-color-primary-light-5);
  padding-left: 8px;
  white-space: normal;
  overflow-wrap: anywhere;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.5;
}
.identity-split-notice strong { color: var(--el-text-color-primary); }
</style>
