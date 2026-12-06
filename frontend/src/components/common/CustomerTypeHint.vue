<template>
  <CollapsibleHint class="customer-type-hint" :title="entityLabel+'类型：选项区别与关联说明'">
    <dl>
      <template v-for="item in CUSTOMER_TYPE_GUIDANCE" :key="item.type">
        <dt>{{ item.type }}</dt><dd>{{ item.description }}</dd>
      </template>
    </dl>
    <p v-for="text in CUSTOMER_TYPE_RELATIONS" :key="text">{{ text }}</p>
  </CollapsibleHint>
</template>
<script setup>
import CollapsibleHint from './CollapsibleHint.vue'
import { CUSTOMER_TYPE_GUIDANCE, CUSTOMER_TYPE_RELATIONS } from '@/utils/customerTypes'
defineProps({entityLabel:{type:String,default:'客户'}})
</script>
<style scoped>
.customer-type-hint{flex-basis:100%;width:100%;line-height:1.7}
dl{margin:0}dt{font-weight:600;color:var(--el-text-color-primary)}dd{margin:0 0 8px;overflow-wrap:anywhere}
</style>
