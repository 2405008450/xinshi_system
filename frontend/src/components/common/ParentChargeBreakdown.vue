<template>
  <div v-for="row in rows" :key="row.currency" class="breakdown" :class="{difference:row.delta!==0}">
    <strong>{{saved?'已保存 · ':''}}{{row.currency}} · 子订单合计 {{row.sum}}</strong>
    <span>母单调整差额 {{row.delta>0?'+':''}}{{(row.delta/100).toFixed(2)}}</span>
    <strong>最终计费 {{row.final}}</strong>
    <span v-if="row.delta">母子金额不一致，请核对折扣、附加费和独立调整。</span>
  </div>
  <div v-if="incomplete" class="difference">母子计费金额不完整或币种不同，暂不能核对。</div>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({saved:Boolean,children:{type:Array,required:true},billing:Object})
const incomplete=computed(()=>{
  const currencies=new Set(props.children.flatMap(row=>Object.keys(row.billingTotals||row.billing_totals||{})))
  return props.children.length&&(!rows.value.length||currencies.size!==rows.value.length||Object.keys(props.billing||{}).length!==rows.value.length)
})
const rows=computed(()=>{
  const values=props.children.map(row=>row.billingTotals||row.billing_totals||{})
  if(!values.length||values.some(row=>!Object.keys(row).length))return []
  return Object.entries(props.billing||{}).flatMap(([currency,total])=>{
    if(total==null||!values.some(v=>v[currency]!=null))return []
    const cents=values.reduce((sum,v)=>sum+Math.round(Number(v[currency]||0)*100),0)
    return [{currency,sum:(cents/100).toFixed(2),delta:Math.round(Number(total)*100)-cents,final:Number(total).toFixed(2)}]
  })
})
</script>
<style scoped>
.breakdown{display:flex;gap:12px;flex-wrap:wrap;margin:8px 0;line-height:1.6}
.difference{color:var(--el-color-danger)}
</style>
