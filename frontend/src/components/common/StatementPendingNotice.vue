<template>
 <aside v-if="rows.length||pending.length" class="statement-pending-notice statement-ui" aria-label="对账单待补原因" @pointerdown.stop @click.stop>
  <strong>待补说明{{rows.length?`（${rows.length} 行金额待补）`:''}} · 以下为可能原因，请核对后处理</strong>
  <ul v-if="rows.length"><li v-for="(row,index) in rows" :key="index">{{row.orderNo}}：{{row.reason}}</li></ul>
  <p v-else>{{pending.join('；')}}</p>
  <p>也可能是计价统计口径不一致、旧单据快照未更新，或母子结构变化后保留了旧母订单行。</p>
  <details><summary>查看其他可能原因与检查方法</summary><ul><li v-for="text in statementPendingChecks" :key="text">{{text}}</li></ul></details>
  <p>待补不是 0 元，合计仅包含已登记金额。核对完成前请勿将单据视为完整账单。</p>
 </aside>
</template>
<script setup>
import {computed} from 'vue'
import {statementPendingRows,statementPendingChecks} from '@/utils/statementPendingReasons'
const props=defineProps({statement:{type:Object,required:true}})
const rows=computed(()=>statementPendingRows(props.statement))
const pending=computed(()=>props.statement.pending||[])
</script>
<style scoped>
.statement-pending-notice{margin:6px 12px;padding:10px 12px;border:1px solid #fecaca;border-radius:6px;background:#fff;color:#b91c1c;font-size:13px;line-height:1.7;overflow-wrap:anywhere;cursor:default;flex:none;max-height:220px;overflow-y:auto}.statement-pending-notice ul{margin:6px 0;padding-left:20px}.statement-pending-notice p{margin:5px 0}.statement-pending-notice summary{cursor:pointer;text-decoration:underline;text-underline-offset:3px}.statement-pending-notice summary:focus-visible{outline:2px solid #b91c1c;outline-offset:3px}@media print{.statement-pending-notice{display:none}}
</style>
