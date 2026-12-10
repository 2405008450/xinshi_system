<template>
  <section class="statistics-exchange-rates" aria-label="统计折算汇率">
    <p>汇总含人民币原币金额；外币按当前登记汇率折合人民币。同一套汇率用于本期、同比和环比，不改写原币金额。</p>
    <p v-for="code in codes.filter(item=>item!=='CNY')" :key="code">{{settings.rates?.[code]?.reference_date||'日期未登记'}}：1 {{code}} = {{settings.rates?.[code]?.rate||'缺少汇率'}} CNY</p>
    <details><summary>查看汇率来源和登记版本</summary>
      <ul><li v-for="code in codes" :key="code">{{code==='CNY'?'CNY：人民币原币直接计入':`${code}：${settings.rates?.[code]?.source||'来源未登记'}`}}</li></ul>
      <p>登记版本：{{settings.revision??'未登记'}}；{{settings.updated_by_name||'系统参考初值'}}。每次查询采用当前登记值。</p>
    </details>
  </section>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({settings:{type:Object,default:()=>({})},currencies:{type:Array,default:()=>[]}})
const codes=computed(()=>[...new Set(['CNY',...props.currencies])].sort())
</script>
<style scoped>
.statistics-exchange-rates{font-size:12px;color:var(--el-text-color-secondary);margin:10px 0;line-height:1.7}.statistics-exchange-rates p{margin:4px 0}summary{cursor:pointer}li{overflow-wrap:anywhere}
</style>
