<template>
  <div class="adjustments" data-dialog-field-search-group :data-dialog-field-search-group-title="label">
    <strong>{{ label }} · {{ currency }}</strong>
    <el-form-item label="折扣比例（%）">
      <el-input-number :model-value="settings?.discount" :min="0" :max="100" :precision="2" :controls="false"
        :disabled="readonly" placeholder="100" :aria-label="label+'折扣比例'" @update:model-value="emit('edit','discount',$event)" />
    </el-form-item>
    <div v-for="basis in ['excl','incl']" :key="basis">
      <el-form-item :label="tax[basis]+'调整后费用'">
        <el-input-number :model-value="settings?.[basis]" :min="0" :precision="2" :controls="false" :disabled="readonly"
          :aria-label="label+tax[basis]+'调整后费用'" :placeholder="money(rows[basis]?.cents)" @update:model-value="emit('edit',basis,$event)" />
      </el-form-item>
      <small>{{ tax[basis] }}小计 {{ money(rows[basis]?.subtotal) }} → 计入 {{ money(rows[basis]?.cents) }}</small>
    </div>
  </div>
</template>
<script setup>
import {quotationMoney} from '@/utils/quotation'
defineProps({label:String,currency:String,settings:Object,rows:Object,readonly:Boolean})
const emit=defineEmits(['edit'])
const tax={excl:'不含税',incl:'含税'}
const money=value=>value==null?'—':quotationMoney(value)
</script>
<style scoped>
.adjustments{display:flex;align-items:flex-start;flex-wrap:wrap;gap:8px 16px;padding:10px 0}
.adjustments strong{align-self:center}
.adjustments .el-form-item{width:150px;margin:0}
.adjustments small{display:block;margin-top:5px;color:var(--el-text-color-regular)}
</style>
