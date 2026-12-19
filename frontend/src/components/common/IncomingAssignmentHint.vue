<template>
  <CollapsibleHint title="什么是未匹配结算单元？">
    <p>结算单元是一次独立收款对应的应收项目，可以是单个订单、合并结算的一组订单，也可以是一张对账单。</p>
    <p>未匹配结算单元表示已找到付款客户和相关项目，但系统未能确定这笔进账应记在哪一笔应收上。例如客户只付了部分款项，到账金额与待收金额不同。</p>
    <p>请核对付款户名、交易时间、金额和账期。确认归属后点击“人工匹配”，选择结算单元和付款阶段，填写匹配说明后登记。多人收到同一笔时，只需一人登记。</p>
  </CollapsibleHint>
</template>
<script setup>
import CollapsibleHint from './CollapsibleHint.vue'
</script>
