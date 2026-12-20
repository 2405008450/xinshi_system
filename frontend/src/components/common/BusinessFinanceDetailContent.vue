<template>
  <div class="business-finance-detail-content">
    <el-descriptions :column="2" border size="small">
      <el-descriptions-item v-for="column in columns" :key="column.key" :label="column.label">
        <DispatchCycle v-if="row.dispatch_cycle&&column.key==='settlement_mode'" :cycle="row.dispatch_cycle" :summary="row.dispatch_summary"/>
        <FinanceAmountCell v-else-if="column.key==='tax_prices'&&!row.dispatch_summary" :module="module" :client-id="row.client_id" :discount-order="row" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/>
        <FinanceManagerRolesCell v-else-if="column.key==='client_manager_name'" :row="row"/>
        <IncomingStatus v-else-if="column.key==='payment_status'" :row="row">{{cell(row,column.key)}}</IncomingStatus>
        <template v-else>{{cell(row,column.key)||'—'}}</template>
      </el-descriptions-item>
    </el-descriptions>
  </div>
</template>
<script setup>
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import IncomingStatus from './IncomingStatus.vue'
import FinanceAmountCell from './FinanceAmountCell.vue'
import FinanceManagerRolesCell from './FinanceManagerRolesCell.vue'
defineProps({module:String,row:{type:Object,required:true},columns:{type:Array,required:true},cell:{type:Function,required:true}})
</script>
<style scoped>.business-finance-detail-content{max-height:560px;overflow-y:auto;overflow-wrap:anywhere;white-space:pre-wrap}</style>
