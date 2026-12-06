<template>
 <section class="interpreter-cost-summary" data-dialog-field-search-group :data-dialog-field-search-group-title="title">
  <h3>{{ title }}</h3>
  <p>{{ description }} 各币种、含税和不含税分别统计，仅汇总已填写的对应口径金额。</p>
  <div v-for="currency in currencies" :key="currency" class="interpreter-cost-currency">
   <el-form-item :label="`不含税${amountLabel} ${currency}`"><ReadonlyField :model-value="totals.excl_tax[currency]??''" source="auto" placeholder="未填写不含税金额" /></el-form-item>
   <el-form-item :label="`含税${amountLabel} ${currency}`"><ReadonlyField :model-value="totals.incl_tax[currency]??''" source="auto" placeholder="未填写含税金额" /></el-form-item>
  </div>
 </section>
</template>
<script setup>
import {computed} from 'vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
const props=defineProps({title:{type:String,required:true},description:String,amountLabel:{type:String,default:'小计'},totals:{type:Object,required:true}})
const currencies=computed(()=>{
 const values=[...new Set([...Object.keys(props.totals.excl_tax),...Object.keys(props.totals.incl_tax)])]
 return values.length?values:['CNY']
})
</script>
<style scoped>
.interpreter-cost-summary{border:1px solid var(--el-border-color);border-radius:8px;margin:16px 0;padding:14px;min-width:0}
.interpreter-cost-summary h3{font-size:14px;font-weight:700;margin:0 0 12px}
.interpreter-cost-summary p{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6}
.interpreter-cost-currency{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.interpreter-cost-summary :deep(.el-form-item){display:flex;flex-direction:column;align-items:stretch;min-width:0}
.interpreter-cost-summary :deep(.el-form-item__label){width:auto!important;justify-content:flex-start}
@media(max-width:640px){.interpreter-cost-currency{grid-template-columns:minmax(0,1fr)}}
</style>
