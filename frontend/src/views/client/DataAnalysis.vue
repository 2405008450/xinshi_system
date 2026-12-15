<template>
  <el-card class="common-page-card">
    <template #header><strong>数据分析</strong></template>
    <el-tabs v-model="activeDimension">
      <el-tab-pane v-for="item in dimensions" :key="item.key" :label="item.label" :name="item.key">
        <ConsultationVolume v-if="activeDimension === item.key && item.key === 'volume'" />
        <ManagerDeals v-else-if="activeDimension === item.key && item.key === 'manager_deals'" />
        <CustomerSourceAnalysis v-else-if="activeDimension === item.key" :key="item.key" :dimension="item.key" />
      </el-tab-pane>
    </el-tabs>
  </el-card>
</template>

<script setup>
import { ref } from 'vue'
import CustomerSourceAnalysis from '@/components/common/CustomerSourceAnalysis.vue'
import ConsultationVolume from '@/components/consultation/ConsultationVolume.vue'
import ManagerDeals from '@/components/consultation/ManagerDeals.vue'
const activeDimension = ref('source')
const dimensions = [
  { key: 'volume', label: '咨询数量' },
  { key: 'manager_deals', label: '客户经理成交' },
  { key: 'source', label: '客户来源' }, { key: 'method', label: '咨询方式' },
  { key: 'type', label: '咨询类型' }, { key: 'keyword', label: '关键词' },
  { key: 'status', label: '咨询状态' }, { key: 'type_status', label: '咨询类型 × 咨询状态' },
  { key: 'type_confirmed', label: '项目类型成交' }, { key: 'source_confirmed', label: '客户来源成交' },
]
</script>
