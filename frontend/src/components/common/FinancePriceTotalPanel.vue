<template>
  <section class="finance-price-total-panel" data-dialog-field-search-group data-dialog-field-search-group-title="单价与总价">
    <h3>单价与总价</h3>
    <section class="finance-unit-price-region" data-dialog-field-search-group data-dialog-field-search-group-title="单价">
      <h4>单价</h4>
      <div class="finance-unit-price-content"><slot name="unit" /></div>
      <FinanceSettingsDisclosure v-if="$slots.fees" title="整理与排版费用" class="finance-additional-fees" :reset-key="resetKey"><slot name="fees" /></FinanceSettingsDisclosure>
    </section>
    <section class="finance-total-price-region" data-dialog-field-search-group data-dialog-field-search-group-title="总价">
      <h4>总价</h4>
      <div class="finance-total-price-content"><slot name="total" /></div>
    </section>
  </section>
</template>
<script setup>
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
defineProps({resetKey:{type:[String,Number],default:''}})
</script>
<style scoped>
.finance-price-total-panel{margin:16px 0;padding:16px;border:1px solid var(--el-border-color);border-radius:8px;min-width:0}
.finance-price-total-panel>h3{font-size:15px;margin:0 0 16px}
.finance-unit-price-region,.finance-total-price-region{min-width:0}
.finance-unit-price-region>h4,.finance-total-price-region>h4{font-size:14px;margin:0 0 12px}
.finance-total-price-region{margin-top:20px;padding-top:18px;border-top:1px solid var(--el-border-color-light)}
.finance-additional-fees{margin-top:16px;padding-top:12px;border-top:1px solid var(--el-border-color-lighter)}
.finance-unit-price-content :deep(>.finance-pricing-region),.finance-total-price-content :deep(>.finance-pricing-region),.finance-total-price-content :deep(>.finance-region){margin:0;padding:0;border:0}
@media(max-width:650px){.finance-price-total-panel{padding:12px}}
</style>
