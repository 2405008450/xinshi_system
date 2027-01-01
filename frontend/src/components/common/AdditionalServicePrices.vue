<template>
 <section class="additional-service-prices" data-dialog-field-search-group data-dialog-field-search-group-title="其他费用">
  <small>按币种分别计费。折扣填 90 表示九折，留空不打折。调整后费用手填优先，清空恢复试算。上级小计汇总下级调整后的费用。</small>
  <template v-for="group in sections" :key="group.key">
  <FinanceSettingsDisclosure :title="group.label" class="fee-section">
  <template v-if="group.key==='services'">
  <div v-if="module!=='translation'" class="service-workload">
   <el-form-item label="当前订单页数"><el-input-number :model-value="workloadCounts?.pages" :min="0" :precision="4" :controls="false" :disabled="readonly" aria-label="当前订单页数" @update:model-value="updateCount('pages',$event)" @change="emit('change')"/></el-form-item>
   <el-form-item label="当前订单份数"><el-input-number :model-value="workloadCounts?.documents" :min="0" :precision="4" :controls="false" :disabled="readonly" aria-label="当前订单份数" @update:model-value="updateCount('documents',$event)" @change="emit('change')"/></el-form-item>
  </div>
  </template>
  <div v-for="kind in group.items" :key="kind.key" class="service-fee-row" data-dialog-field-search-group :data-dialog-field-search-group-title="kind.label">
   <template v-if="kind.custom">
    <el-form-item label="费用名称" :error="!fees[kind.key].name.trim()?'请填写费用名称':''"><el-input :model-value="fees[kind.key].name" maxlength="80" :disabled="readonly" @update:model-value="update(kind.key,'name',$event)"/></el-form-item>
    <el-button link type="danger" :disabled="readonly" @click="removeFee(kind.index)">移除此项</el-button>
   </template>
   <el-form-item :label="kind.label+(kind.custom||kind.key==='courier'?'不含税单价':'（不含税）')"><FinanceNumberInput :module="module" :client-id="clientId" kind="unit_price" :model-value="priceValue(kind.key,'excl_tax')" :min="0" :precision="6" :controls="false" :disabled="readonly" :aria-label="kind.label+'不含税金额'" placeholder="未填写不计费" @update:model-value="updatePrice(kind.key,'excl_tax',$event)" @change="emit('change')"/></el-form-item>
   <el-form-item label="含税单价"><FinanceNumberInput :module="module" :client-id="clientId" kind="unit_price" :model-value="priceValue(kind.key,'incl_tax')" :min="0" :precision="6" :controls="false" :disabled="readonly" :aria-label="kind.label+'含税金额'" @update:model-value="updatePrice(kind.key,'incl_tax',$event)" @change="emit('change')"/></el-form-item><el-form-item v-if="kind.custom" label="自定义单位" :error="!fees[kind.key].unit.trim()?'请填写单位':''"><el-input :model-value="fees[kind.key].unit" maxlength="24" :disabled="readonly" @update:model-value="update(kind.key,'unit',$event)"/></el-form-item>
   <el-form-item v-else label="单位"><el-select :teleported="false" :model-value="fees[kind.key].unit" :disabled="readonly" :aria-label="kind.label+'单位'" @update:model-value="update(kind.key,'unit',$event);emit('change')"><template v-if="group.key==='services'"><el-option label="份" value="documents"/><el-option label="页" value="pages"/></template><template v-else><el-option value="次"/><el-option value="份"/></template></el-select></el-form-item>
   <el-form-item label="货币"><el-select :teleported="false" :model-value="fees[kind.key].currency" :disabled="readonly" :aria-label="kind.label+'货币'" filterable @update:model-value="update(kind.key,'currency',$event);emit('change')"><el-option v-for="code in currencies" :key="code" :value="code"/></el-select></el-form-item>
   <template v-if="group.key==='services'">
   <el-form-item label="取量方式"><el-select :teleported="false" :model-value="fees[kind.key].quantity_mode" :disabled="readonly" :aria-label="kind.label+'取量方式'" @update:model-value="updateQuantityMode(kind.key,$event)"><el-option label="自动取量" value="auto"/><el-option label="人工调整" value="manual"/></el-select></el-form-item>
   <el-form-item v-if="fees[kind.key].quantity_mode==='manual'" label="计费数量（人工）"><el-input-number :model-value="fees[kind.key].quantity_override" :min="0" :precision="4" :controls="false" :disabled="readonly" :aria-label="kind.label+'人工数量'" placeholder="请填写计费数量" @update:model-value="update(kind.key,'quantity_override',$event);emit('change')"/></el-form-item>
   <el-form-item :label="fees[kind.key].quantity_mode==='manual'?'自动取量参考':'自动取量'"><ReadonlyField :model-value="quantityText(kind.key)" source="auto"/></el-form-item>
   </template>
   <el-form-item v-else label="工作量"><el-input-number :model-value="fees[kind.key].quantity_override" :min="0" :precision="4" :controls="false" :disabled="readonly" :aria-label="kind.label+'工作量'" @update:model-value="update(kind.key,'quantity_override',$event)"/></el-form-item>
   <FeeAdjustmentRow :label="kind.label" :currency="fees[kind.key].currency" :settings="fees[kind.key]" :rows="detail(kind.key)" :readonly="readonly" @edit="(field,value)=>update(kind.key,field,value)"/>
  </div>
  <el-button v-if="group.key==='custom'" :disabled="readonly" @click="addFee">＋ 添加其他费用</el-button>
  <small v-if="group.key==='services'">默认取当前订单页数或份数，人工调整仅影响当前费用。</small>
  <template v-if="group.key!=='courier'">
   <FeeAdjustmentRow v-for="row in summaries(group.key)" :key="row.key" :label="group.key==='services'?'整理与排版合计':'自定义费用合计'" :currency="row.currency" :settings="form.groups[row.key]" :rows="row" :readonly="readonly" @edit="(field,value)=>updateGroup(row.key,field,value)"/>
  </template>
  </FinanceSettingsDisclosure>
  </template>
  <FeeAdjustmentRow v-for="row in summaries('total')" :key="row.key" label="其他费用合计" :currency="row.currency" :settings="form.groups[row.key]" :rows="row" :readonly="readonly" @edit="(field,value)=>updateGroup(row.key,field,value)"/>
 </section>
</template>
<script setup>
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import FeeAdjustmentRow from './FeeAdjustmentRow.vue'
import FinanceSettingsDisclosure from './FinanceSettingsDisclosure.vue'
import {computed} from 'vue'
import {serviceFeeKinds,serviceFeesForm,serviceFeeQuantity,translationFees} from '@/utils/additionalServiceFees'
import ReadonlyField from './ReadonlyField.vue'
const props=defineProps({clientId:[String,Number],modelValue:Object,workloadCounts:Object,matrix:Object,rates:Array,module:{type:String,default:'translation'},taxBasis:{type:String,default:'excl_tax'},readonly:Boolean})
const emit=defineEmits(['update:modelValue','update:workloadCounts','change'])
const currencies=['CNY','USD','EUR','HKD','GBP','JPY','KRW','AUD','CAD','SGD']
const form=computed(()=>serviceFeesForm(props.modelValue))
const sections=computed(()=>[
 {key:'services',label:'整理与排版费用',items:serviceFeeKinds},
 {key:'courier',label:'快递费用',items:[{key:'courier',label:'快递'}]},
 {key:'custom',label:'自定义费用（'+form.value.custom.length+'）',items:form.value.custom.map((_,index)=>({key:'custom'+index,label:'费用 '+(index+1),index,custom:true}))}
])
const fees=computed(()=>({...form.value,...Object.fromEntries(form.value.custom.map((item,i)=>['custom'+i,item]))}))
const context=computed(()=>({matrix:props.matrix,counts:props.workloadCounts,rates:props.rates}))
const results=computed(()=>['excl','incl'].map(basis=>translationFees(form.value,context.value,basis)))
function detail(key){
 const [excl,incl]=results.value.map(result=>result.details.find(row=>row.kind===key))
 return {excl,incl}
}
function summaries(group){
 return results.value[0].summaries.filter(row=>row.group===group).map(excl=>({...excl,excl,incl:results.value[1].summaries.find(row=>row.key===excl.key)}))
}
function commit(patch){emit('update:modelValue',{...form.value,...patch});emit('change')}
function replaceFee(key,item){
 if(key.startsWith('custom'))commit({custom:form.value.custom.map((row,i)=>key==='custom'+i?item:row)})
 else commit({[key]:item})
}
function update(key,field,value){replaceFee(key,{...fees.value[key],[field]:value??null})}
function addFee(){commit({custom:[...form.value.custom,serviceFeesForm({custom:[{name:'',unit:'次'}]}).custom[0]]})}
function removeFee(index){commit({custom:form.value.custom.filter((_,i)=>i!==index)})}
function updateGroup(key,field,value){
 const groups=form.value.groups
 commit({groups:{...groups,[key]:{...groups[key],[field]:value??null}}})
}
function priceValue(key,basis){const fee=fees.value[key];return fee.tax_prices['unit_price_'+basis]??(fee.tax_basis===basis||fee.tax_basis==='legacy'&&basis==='excl_tax'?fee.amount:null)}
function updatePrice(key,basis,value){
 const fee=fees.value[key],tax={unit_price_excl_tax:priceValue(key,'excl_tax'),unit_price_incl_tax:priceValue(key,'incl_tax'),['unit_price_'+basis]:value??null}
 const preferred=props.taxBasis==='incl_tax'?'incl_tax':'excl_tax',other=preferred==='incl_tax'?'excl_tax':'incl_tax'
 const selected=tax['unit_price_'+preferred]!=null?preferred:other
 replaceFee(key,{...fee,amount:tax['unit_price_'+selected]??null,tax_basis:selected,tax_prices:tax})
}
function updateCount(key,value){emit('update:workloadCounts',{...props.workloadCounts,[key]:value??null})}
function updateQuantityMode(key,mode){
 const fee=fees.value[key]
 replaceFee(key,{...fee,quantity_mode:mode,quantity_override:mode==='manual'?fee.quantity_override??serviceFeeQuantity(fee.unit,context.value).quantity:null})
}
function quantityText(key){const fee=fees.value[key],result=serviceFeeQuantity(fee.unit,context.value);return result.quantity==null?'数量待补':result.quantity+' '+(fee.unit==='pages'?'页':'份')+' · '+result.source}
</script>
<style scoped>.fee-section{padding:12px 0;border-bottom:1px solid var(--el-border-color-lighter)}.service-fee-row>.adjustments{flex-basis:100%}.additional-service-prices{padding:12px;border:1px solid var(--el-border-color);border-radius:6px;margin:10px 0}.additional-service-prices h4{margin:0 0 12px}.service-fee-row,.service-workload{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}.service-fee-row+.service-fee-row{border-top:1px dashed #cbd5e1;padding-top:10px}.service-fee-row .el-form-item{width:155px;margin:0 0 10px}.service-fee-row .el-select{width:100%}.service-fee-total{margin-bottom:15px}.additional-service-prices small{display:block;color:var(--el-text-color-secondary);line-height:1.6}</style>
