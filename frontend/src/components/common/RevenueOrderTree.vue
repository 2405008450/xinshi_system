<template>
 <el-table :data="visibleRows" row-key="id" border size="small" :max-height="height" :empty-text="emptyText">
  <el-table-column label="序号" width="110" align="center"><template #default="{row}"><div class="revenue-order-index"><span>{{row.sequence}}</span><TableExpandButton v-if="row.childCount" :expanded="expanded.has(row.id)" :count="row.childCount" expand-label="展开子订单" collapse-label="收起子订单" @click="toggle(row.id)"/></div></template></el-table-column>
  <el-table-column label="订单号／项目名称" min-width="210"><template #default="{row}"><div :style="{paddingInlineStart:Math.min(row.treeDepth,4)*12+'px'}"><strong>{{row.order_no||'未登记订单号'}}</strong><div>{{row.project_name||'—'}}</div><FinancePageSplitHint :row="row" /></div></template></el-table-column>
  <el-table-column v-if="pending" label="待补内容" min-width="190"><template #default="{row}">{{row.reasons?.length?row.reasons.join('、'):row.has_pending?'下级有待补订单，点击数量展开':'无需补充'}}</template></el-table-column>
  <template v-else>
   <el-table-column prop="date" label="归属日期" width="100"/>
   <el-table-column label="单价" min-width="190"><template #default="{row}"><div v-for="(price,index) in row.prices||[]" :key="index" class="revenue-order-rate"><strong v-if="price.label">{{price.label}}</strong><div v-if="price.excl!=null">不含税 {{formatUnitPrice(price.excl,price,row)}}</div><div v-if="price.incl!=null">含税 {{formatUnitPrice(price.incl,price,row)}}</div><div v-if="price.legacy!=null">{{formatUnitPrice(price.legacy,price,row)}}</div></div><span v-if="!row.prices?.length">{{row.pricing_mode==='fixed'?'固定收费':'—'}}</span></template></el-table-column>
   <el-table-column label="总价" min-width="198"><template #default="{row}"><FinanceAmountCell :client-id="row.client_id||clientId" :module="row.module||module" :discount-order="row" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/></template></el-table-column>
  </template>
 </el-table>
</template>
<script setup>
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import {computed,ref,watch} from 'vue'
import TableExpandButton from './TableExpandButton.vue'
import FinanceAmountCell from './FinanceAmountCell.vue'
import {revenueOrderTree,visibleRevenueOrders} from '@/utils/revenueOrderTree'
import {statisticsMoneyText} from '@/utils/statisticsMoney'
import {metricName} from '@/utils/translationQuantityBasis'
const props=defineProps({clientId:[String,Number],module:String,orders:{type:Array,default:()=>[]},pending:Boolean,height:{type:[String,Number],default:360},emptyText:{type:String,default:'暂无订单'}})
const expanded=ref(new Set())
const tree=computed(()=>revenueOrderTree(props.orders))
const visibleRows=computed(()=>visibleRevenueOrders(tree.value,expanded.value))
watch(()=>props.orders,()=>expanded.value=new Set())
function toggle(id){const next=new Set(expanded.value);if(next.has(id))next.delete(id);else next.add(id);expanded.value=next}
function formatUnitPrice(value,price,row){
  const client=row.client_id||props.clientId
  const shown=statisticsMoneyText(value,client,row.module||props.module,'unit_price')
  return `${price.currency} ${shown}${price.unit?` / ${String(price.unit_size||1)==='1'?'':price.unit_size}${metricName(price.unit)}`:''}`}
</script>
<style scoped>.revenue-order-index{display:flex;align-items:center;justify-content:center;gap:6px}.revenue-order-rate+.revenue-order-rate{margin-top:6px}:deep(.cell){overflow-wrap:anywhere}</style>
