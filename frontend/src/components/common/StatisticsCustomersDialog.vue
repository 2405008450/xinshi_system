<template><DraggableFormDialog v-model="visible" :title="title+' · 客户明细'" width="min(1000px, calc(100vw - 32px))" top="6vh" append-to-body><p>共 {{customers.length}} 个客户，每页10条</p><StatisticsTable :rows="customers" :columns="columns" :page-size="10"><template #cell="{row,column,value}"><ClientManagementLink v-if="column.key==='client_short_name'" :row="row" :value="value"/><StatisticsOrderDetails :module="module" :client-id="row.client_id" v-else-if="column.key==='order_count'" :orders="row.orders" :label="value" :show-money="false"/><div v-else-if="column.key==='amount'" class="customer-amount">{{value}}</div><span v-else>{{value}}</span></template></StatisticsTable><template #footer><el-button @click="visible=false">关闭</el-button></template></DraggableFormDialog></template>
<script setup>
import {computed,ref} from 'vue'
import {statisticsAmountScope,statisticsMoneyText} from '@/utils/statisticsMoney'
const props=defineProps({module:String})
import StatisticsTable from './StatisticsTable.vue'
import StatisticsOrderDetails from './StatisticsOrderDetails.vue'
import ClientManagementLink from './ClientManagementLink.vue'
const visible=ref(false),title=ref(''),customers=ref([])
const showAmount=ref(false)
const amountColumn={
  key:'amount',label:'金额',width:190,
  format:row=>row.amountLines.map(line=>[line.label,line.currency,statisticsMoneyText(line.amount,row.amountScope,props.module)].filter(Boolean).join(' ')).join('\n'),
  sort:row=>Number(row.amountLines[0]?.amount??-Infinity),
}
const columns=computed(()=>[
  {key:'client_short_name',label:'客户简称'},
  {key:'client_name',label:'客户全称',width:240},
  {key:'order_count',label:'订单数'},
  ...(showAmount.value?[amountColumn]:[]),
  {key:'cohort',label:'新老客户',format:row=>({new:'新客户',old:'老客户'}[row.cohort]||'—')},
])
function open(label,rows,amounts=new Map()){
  showAmount.value=amounts.size>0
  const grouped=new Map()
  for(const row of rows){
    const key=row.client_id||row.key||row.id||row.order_no
    if(!grouped.has(key))grouped.set(key,{...row,amountLines:amounts.get(key)||[],client_short_name:row.client_short_name||row.client_name||'未关联客户',orders:[],order_count:0,sources:[]})
    const item=grouped.get(key)
    item.order_count+=Number(row.order_count??1)
    item.orders.push(...(row.orders||[row]))
    item.sources.push(row)
  }
  title.value=label
  customers.value=[...grouped.values()].map(({sources,...row})=>({...row,amountScope:statisticsAmountScope(sources,props.module,row.client_id)}))
  visible.value=true
}
defineExpose({open})
</script>
<style scoped>.customer-amount{white-space:pre-line;font-variant-numeric:tabular-nums}</style>
