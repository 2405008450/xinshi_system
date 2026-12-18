<template>
  <section class="registered-payment-reviews" aria-label="原付款与银行进账核对">
    <div class="review-heading">
      <strong>进账核对（{{ reviews.length }}）</strong>
      <span>已关联原付款，未重复入账。请到「查账追账 → 进账核对」核实或调整。</span>
    </div>
    <el-alert v-for="item in expanded ? reviews : reviews.slice(0,2)" :key="item.paymentId"
      :type="item.reason ? 'error' : 'success'" :closable="false" show-icon>
      <template #title>
        {{ item.reason || item.resolution || '系统自动核对' }} · {{ item.stageLabel }} · 登记 {{ item.currency }} {{ paymentAmount(item.amount) }}
      </template>
      <p>银行进账　{{ item.transactionCurrency }} {{ paymentAmount(item.transactionAmount) }} · {{ item.account }} · {{ item.dateOnly ? item.at?.slice(0,10) : formatBusinessDateTime(item.at) }}
        <span v-if="item.payer"> · 对方户名 {{ item.payer }}</span>
      </p>
      <p v-if="item.conversion">
        原登记折算（仅供核对）　{{ item.conversion.day }} 汇率 1 {{ item.currency }} = {{ item.conversion.rate }} CNY
        · 折合人民币 {{ paymentAmount(item.conversion.converted) }} 元 · 与进账差额 {{ formatFinanceGap(item.conversion.gap,module,clientId) }} 元
      </p>
      <p>关联时的付款登记　{{ item.method }} · {{ item.startDate }}
        <template v-if="item.endDate && item.endDate!==item.startDate"> 至 {{ item.endDate }}</template>
        <template v-else-if="item.time"> {{ item.time }}</template>
        <span v-if="item.period"> · 账期 {{ item.period }}</span>
      </p>
      <p v-if="item.reviewer">核实人 {{ item.reviewer }} · {{ formatBusinessDateTime(item.reviewedAt) }}</p>
      <p v-if="item.matchNote">匹配说明　{{ item.matchNote }}</p>
      <p v-if="item.differenceReason">差额原因　{{ item.differenceReason }}</p>
    </el-alert>
    <el-button v-if="reviews.length>2" link type="primary" :aria-expanded="expanded" @click="expanded=!expanded">
      {{ expanded ? '收起' : '展开其余 '+(reviews.length-2)+' 条' }}
    </el-button>
  </section>
</template>

<script setup>
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {formatFinanceGap} from '@/utils/financeGap'
const paymentAmount=value=>formatFinanceAmount(value,props.module,2,'未填写','total',props.clientId)
import { ref, watch } from 'vue'
import { formatBusinessDateTime } from '@/utils/dateTime'

const props = defineProps({module:{type:String,default:'translation'},clientId:[String,Number],reviews:{type:Array,required:true}})
const expanded = ref(false)
watch(()=>props.reviews[0]?.paymentId,()=>{expanded.value=false})
</script>

<style scoped>
.registered-payment-reviews{margin-bottom:12px;overflow-wrap:anywhere}
.review-heading{display:flex;gap:4px 12px;align-items:baseline;flex-wrap:wrap}
.review-heading span{color:var(--el-text-color-secondary);font-size:13px}
.registered-payment-reviews .el-alert{margin-top:8px}
.registered-payment-reviews p{margin:4px 0;line-height:1.5}
</style>
