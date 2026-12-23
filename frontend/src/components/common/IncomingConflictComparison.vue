<template>
  <el-popover trigger="click" placement="left" :width="760" :popper-style="{maxWidth:'calc(100vw - 32px)'}" title="再次提取结果冲突 · 流水详情">
    <template #reference><el-button link type="danger" @click.stop>查看冲突对比</el-button></template>
    <div class="compare">
      <p>原核对记录已保留，本次未自动入账。请对照银行原图核实标红字段。</p>
      <p v-if="!row.conflict_originals?.length">未找到对应的历史记录，请查看原提取表。</p>
      <section v-for="(old,i) in row.conflict_originals" :key="i">
        <b v-if="row.conflict_originals.length>1">可能关联的原记录 {{i+1}}</b>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="原核对结果">{{old.label||old.resolution||'待核实'}}</el-descriptions-item>
          <el-descriptions-item label="核对人">{{old.reviewer||(old.label?'系统':'-')}}</el-descriptions-item>
          <el-descriptions-item v-if="old.match_note" label="匹配说明" :span="2">{{old.match_note}}</el-descriptions-item>
        </el-descriptions>
        <table>
          <thead><tr><th>字段</th><th>原核对记录</th><th>本次提取</th></tr></thead>
          <tbody><tr v-for="[key,label] in fields" :key="key" :class="{changed:key!=='extracted_at'&&value(old,key)!==value(row,key)}">
            <th>{{label}}</th><td>{{value(old,key)}}</td><td>{{value(row,key)}}</td>
          </tr></tbody>
        </table>
      </section>
    </div>
  </el-popover>
</template>
<script setup>
import {formatBusinessDateTime} from '@/utils/dateTime'
defineProps({row:{type:Object,required:true}})
const fields=[['transaction_no','截图笔次'],['payer','对方户名'],['amount','交易金额'],['currency','币种'],['at','交易时间'],['counterparty','对方账号'],['serial','银行流水号'],['transaction_remark','交易备注'],['extracted_at','提取时间']]
function value(row,key){
  const v=row[key]
  if(key==='currency')return v||'CNY'
  if(v==null||v==='')return '-'
  if(key==='at'&&row.date_only)return v.slice(0,10)
  return ['at','extracted_at'].includes(key)?formatBusinessDateTime(v):String(v)
}
</script>
<style scoped>
.compare{max-height:min(560px,65vh);overflow:auto;overflow-wrap:anywhere}
table{width:100%;table-layout:fixed;border-collapse:collapse;margin:8px 0 18px}
th,td{border:1px solid var(--el-border-color);padding:6px;text-align:left}
th:first-child{width:20%}
.changed{color:#ba2424;background:#fff1f0;font-weight:600}
</style>
