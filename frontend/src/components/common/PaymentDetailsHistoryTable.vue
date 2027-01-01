<template>
  <el-table v-if="payments.length" :data="payments" border size="small" max-height="300">
    <el-table-column v-if="payments.some(row=>row.currency)" prop="currency" label="币种" width="75" />
    <el-table-column label="阶段" width="80"><template #default="{row}">{{({full:'全款',deposit:'定金',mid:'中期款',final:'尾款'})[row.stage_type]||row.stage_type}}</template></el-table-column>
    <el-table-column prop="stage_no" label="期次" width="65" />
    <el-table-column label="预定金额" min-width="90"><template #default="{row}">{{paymentAmount(row.planned_amount)}}</template></el-table-column>
    <el-table-column label="实际金额" min-width="90"><template #default="{row}">{{paymentAmount(row.actual_amount)}}</template></el-table-column>
    <el-table-column label="付款时间" min-width="160"><template #default="{row}">{{paymentTimingLabel(row.payment_timing)||(row.payment_time?formatDateTime(row.payment_time):'未填写')}}</template></el-table-column>
    <el-table-column prop="payment_method" label="付款方式" min-width="120" />
    <el-table-column label="确认人" min-width="100"><template #default="{row}">{{row.confirmed_by_name || '未记录'}}</template></el-table-column>
    <el-table-column label="确认时间" min-width="175"><template #default="{row}">{{row.confirmed_at ? formatDateTime(row.confirmed_at) : '未记录'}}</template></el-table-column>
    <el-table-column label="信实收款截图及备注" min-width="220"><template #default="{row}"><ScreenshotText v-if="row.receipt_proofs" :text="row.receipt_proofs"/><span v-else>-</span></template></el-table-column>
    <el-table-column v-if="payments.some(row=>row.payment_timing?.transfer?.proofs)" label="客户经理支付截图及备注" min-width="220">
      <template #default="{row}"><ScreenshotText v-if="row.payment_timing?.transfer?.proofs" :text="row.payment_timing.transfer.proofs"/><span v-else>-</span></template>
    </el-table-column>
    <el-table-column label="客户支付截图及备注" min-width="220"><template #default="{row}"><ScreenshotText v-if="row.proofs" :text="row.proofs" /><span v-else>-</span></template></el-table-column>
  </el-table>
</template>
<script setup>
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
const paymentAmount=value=>formatFinanceAmount(value,props.module,2,'未填写','total',props.clientId)
import {paymentTimingLabel} from '@/utils/paymentTiming'
import ScreenshotText from './ScreenshotText.vue'
import {formatBusinessDateTime as formatDateTime} from '@/utils/dateTime'
const props=defineProps({module:{type:String,default:'translation'},clientId:[String,Number],payments:{type:Array,default:()=>[]}})
</script>
