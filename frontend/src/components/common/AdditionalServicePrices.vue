<template>
 <section class="additional-service-prices" data-dialog-field-search-group data-dialog-field-search-group-title="整理与排版单价">
  <h4 data-dialog-field-search-group-title>整理与排版单价</h4>
  <div v-if="module!=='translation'" class="service-workload">
   <el-form-item label="当前订单页数"><el-input-number :model-value="workloadCounts?.pages" :min="0" :precision="4" :controls="false" :disabled="readonly" aria-label="当前订单页数" @update:model-value="updateCount('pages',$event)" @change="emit('change')"/></el-form-item>
   <el-form-item label="当前订单份数"><el-input-number :model-value="workloadCounts?.documents" :min="0" :precision="4" :controls="false" :disabled="readonly" aria-label="当前订单份数" @update:model-value="updateCount('documents',$event)" @change="emit('change')"/></el-form-item>
  </div>
  <div v-for="kind in serviceFeeKinds" :key="kind.key" class="service-fee-row" :data-dialog-field-search-label="kind.label">
   <el-form-item :label="kind.label+'（不含税）'"><FinanceNumberInput :module="module" :client-id="clientId" kind="unit_price" :model-value="priceValue(kind.key,'excl_tax')" :min="0" :precision="6" :controls="false" :disabled="readonly" :aria-label="kind.label+'不含税金额'" placeholder="未填写不计费" @update:model-value="updatePrice(kind.key,'excl_tax',$event)" @change="emit('change')"/></el-form-item>
   <el-form-item label="含税金额"><FinanceNumberInput :module="module" :client-id="clientId" kind="unit_price" :model-value="priceValue(kind.key,'incl_tax')" :min="0" :precision="6" :controls="false" :disabled="readonly" :aria-label="kind.label+'含税金额'" @update:model-value="updatePrice(kind.key,'incl_tax',$event)" @change="emit('change')"/></el-form-item><el-form-item label="单位"><el-select :teleported="false" :model-value="fees[kind.key].unit" :disabled="readonly" :aria-label="kind.label+'单位'" @update:model-value="update(kind.key,'unit',$event);emit('change')"><el-option label="份" value="documents"/><el-option label="页" value="pages"/></el-select></el-form-item>
   <el-form-item label="货币"><el-select :teleported="false" :model-value="fees[kind.key].currency" :disabled="readonly" :aria-label="kind.label+'货币'" filterable @update:model-value="update(kind.key,'currency',$event);emit('change')"><el-option v-for="code in currencies" :key="code" :value="code"/></el-select></el-form-item>
   <el-form-item label="取量方式"><el-select :teleported="false" :model-value="fees[kind.key].quantity_mode" :disabled="readonly" :aria-label="kind.label+'取量方式'" @update:model-value="updateQuantityMode(kind.key,$event)"><el-option label="自动取量" value="auto"/><el-option label="人工调整" value="manual"/></el-select></el-form-item>
   <el-form-item v-if="fees[kind.key].quantity_mode==='manual'" label="计费数量（人工）"><el-input-number :model-value="fees[kind.key].quantity_override" :min="0" :precision="4" :controls="false" :disabled="readonly" :aria-label="kind.label+'人工数量'" placeholder="请填写计费数量" @update:model-value="update(kind.key,'quantity_override',$event);emit('change')"/></el-form-item>
   <el-form-item :label="fees[kind.key].quantity_mode==='manual'?'自动取量参考':'自动取量'"><ReadonlyField :model-value="quantityText(kind.key)" source="auto"/></el-form-item>
   <div class="service-fee-total">小计：{{line(kind.key)?.total==null?(fees[kind.key].amount==null?'未填写': '数量待补'):fees[kind.key].currency+' '+formatFinanceSubtotal(line(kind.key).total,module,'-',clientId)}}</div>
  </div>
  <small>默认按当前订单页数／份数自动取量；可分别选择人工调整，仅改变该项计费数量，不修改订单工作量。切回自动取量后跟随最新工作量。费用按当前计费税口径计入总价，不换算币种。</small>
 </section>
</template>
<script setup>
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {formatFinanceSubtotal} from '@/utils/financeAmountDisplay'
import {computed} from 'vue'
import {serviceFeeKinds,serviceFeesForm,serviceFeeQuantity,additionalFeeLines} from '@/utils/additionalServiceFees'
import ReadonlyField from './ReadonlyField.vue'
const props=defineProps({clientId:[String,Number],modelValue:Object,workloadCounts:Object,matrix:Object,rates:Array,module:{type:String,default:'translation'},taxBasis:{type:String,default:'excl_tax'},readonly:Boolean})
const emit=defineEmits(['update:modelValue','update:workloadCounts','change'])
const currencies=['CNY','USD','EUR','HKD','GBP','JPY','KRW','AUD','CAD','SGD']
const fees=computed(()=>serviceFeesForm(props.modelValue)),context=computed(()=>({matrix:props.matrix,counts:props.workloadCounts,rates:props.rates}))
const lines=computed(()=>additionalFeeLines(fees.value,context.value)),line=key=>lines.value.find(item=>item.kind===key)
function update(key,field,value){emit('update:modelValue',{...fees.value,[key]:{...fees.value[key],[field]:value??null}})}
function priceValue(key,basis){const fee=fees.value[key];return fee.tax_prices['unit_price_'+basis]??(fee.tax_basis===basis||fee.tax_basis==='legacy'&&basis==='excl_tax'?fee.amount:null)}
function updatePrice(key,basis,value){
 const fee=fees.value[key],tax={unit_price_excl_tax:priceValue(key,'excl_tax'),unit_price_incl_tax:priceValue(key,'incl_tax'),['unit_price_'+basis]:value??null}
 const preferred=props.taxBasis==='incl_tax'?'incl_tax':'excl_tax',other=preferred==='incl_tax'?'excl_tax':'incl_tax'
 const selected=tax['unit_price_'+preferred]!=null?preferred:other
 emit('update:modelValue',{...fees.value,[key]:{...fee,amount:tax['unit_price_'+selected]??null,tax_basis:selected,tax_prices:tax}})
}
function updateCount(key,value){emit('update:workloadCounts',{...props.workloadCounts,[key]:value??null})}
function updateQuantityMode(key,mode){const fee=fees.value[key];emit('update:modelValue',{...fees.value,[key]:{...fee,quantity_mode:mode,quantity_override:mode==='manual'?fee.quantity_override??serviceFeeQuantity(fee.unit,context.value).quantity:null}});emit('change')}
function quantityText(key){const fee=fees.value[key],result=serviceFeeQuantity(fee.unit,context.value);return result.quantity==null?'数量待补':result.quantity+' '+(fee.unit==='pages'?'页':'份')+' · '+result.source}
</script>
<style scoped>.additional-service-prices{padding:12px;border:1px solid var(--el-border-color);border-radius:6px;margin:10px 0}.additional-service-prices h4{margin:0 0 12px}.service-fee-row,.service-workload{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}.service-fee-row+.service-fee-row{border-top:1px dashed #cbd5e1;padding-top:10px}.service-fee-row .el-form-item{width:155px;margin:0 0 10px}.service-fee-row .el-select{width:100%}.service-fee-total{margin-bottom:15px}.additional-service-prices small{display:block;color:var(--el-text-color-secondary);line-height:1.6}</style>
