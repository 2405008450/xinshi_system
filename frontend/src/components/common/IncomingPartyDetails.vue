<template>
  <el-popover v-if="fields.length" trigger="click" placement="left" :width="760"
    :popper-style="{maxWidth:'calc(100vw - 32px)'}" popper-class="incoming-party-popover"
    :title="row.payer ? row.payer + ' · 流水详情' : '流水详情'">
    <template #reference>
      <el-button link type="primary" class="party-name" :data-field-copy="row.payer ? 'true' : undefined" data-field-copy-label="公司名／对方户名" title="点击查看流水详情" @click.stop>
        {{ row.payer || '查看流水详情' }}
      </el-button>
    </template>
    <div class="party-details">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item v-for="(field, index) in fields" :key="index" :label="field.label"
          :span="/备注|用途|附言/.test(field.label) || field.value.length > 30 ? 2 : 1">
          <span class="party-value">{{ field.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </div>
  </el-popover>
  <span v-else-if="row.payer" data-field-copy="true" data-field-copy-label="公司名／对方户名">{{ row.payer }}</span>
</template>

<script setup>
import { computed } from 'vue'
import { receiptDetails } from '@/utils/incomingAccounts'

const props = defineProps({ row: { type: Object, required: true } })
const fields = computed(() => receiptDetails(props.row))
</script>

<style scoped>
.party-name { max-width: 100%; height: auto; text-align: left; padding: 0; }
.party-name :deep(span), .party-value { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
.party-details { max-height: min(560px, calc(100vh - 120px)); overflow-y: auto; }
.party-details :deep(.el-descriptions__label) { width: 100px; }
:global(.incoming-party-popover .el-popover__title) { overflow-wrap: anywhere; }
</style>
