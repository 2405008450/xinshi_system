<template>
  <CollectionFollowupPanel :module="module" :query="query" :ledger-clients="ledgerClients" @filter-change="page=1" @reset="resetFilters">
    <template #ledger="context">
      <div class="collection-table-settings"><TableColumnSettings v-model="selectedKeys" :columns="columns" :settings-key="settingsKey" @reset="resetColumns"/></div>
      <FinanceAuditTable collection :rows="pageRows(context)" :columns="visibleColumns" :settings-key="settingsKey" :module="module" :can-write="canWrite" :offset="(page-1)*pageSize" :column-filters="fieldFilters" @filter="changeFilter" @sort="changeSort" @price="emit('price',$event)" @statement="emit('statement',$event)">
        <template #followupCount="{row}"><el-button link type="primary" title="该客户在当前项目类型下的跟进次数" @click="context.openHistory(client(row))">{{row.followupKnown?(row.followup?.count||0)+' 次':'待核对'}}</el-button></template>
        <template #followupPeople="{row}"><span v-for="person in row.followup?.people||[]" :key="person.person_id||person.person_name" class="collection-person-count">{{person.person_name}} {{person.count}} 次</span><span v-if="row.followupKnown&&!row.followup?.count">尚无跟进</span></template>
        <template #operations><el-table-column label="操作" fixed="right" width="240"><template #default="{row}"><el-button v-if="row.methods.includes('special')" link type="primary" @click="emit('statement',{...row.projects[0],client_id:row.customerId,auditStatementMode:'special'})">特殊结算</el-button><el-button v-else link type="primary" @click="emit('price',row.projects[0])">价格与付款</el-button><el-button v-if="canWrite" link type="primary" @click="context.add(client(row))">新增跟进点</el-button><el-button link @click="context.openHistory(client(row))">查看跟进过程</el-button></template></el-table-column></template>
      </FinanceAuditTable>
      <StatisticsMoneySummary v-if="!incomplete" v-bind="moneySummary(context)"/>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="filteredRows(context).length" layout="total,sizes,prev,pager,next" @size-change="page=1"/>
    </template>
  </CollectionFollowupPanel>
</template>
<script setup>
import {financeClientId,financeSummaryModule} from '@/utils/financeAmountDisplay'
import {computed,reactive,ref,watch} from 'vue'
import StatisticsMoneySummary from './StatisticsMoneySummary.vue'
import CollectionFollowupPanel from './CollectionFollowupPanel.vue'
import FinanceAuditTable from './FinanceAuditTable.vue'
import TableColumnSettings from './TableColumnSettings.vue'
import {useTableColumns} from '@/composables/useTableColumns'
import {useTableColumnOrder} from '@/composables/useTableColumnOrder'
import {financeAuditColumns,arrangeCollectionRows,auditMoneyRows} from '@/utils/financeAuditRows'
const props=defineProps({module:{type:String,default:'translation'},query:{type:Object,default:()=>({})},rows:{type:Array,default:()=>[]},canWrite:Boolean,incomplete:Boolean,ledgerClients:Array})
const emit=defineEmits(['price','statement'])
const keys=['manager','customer','subClient','pricing','settlement','amount','paymentStatus','received','difference','notes','followupCount','followupPeople']
const definitions=[...financeAuditColumns,{key:'followupCount',label:'跟进次数',width:120},{key:'followupPeople',label:'各跟进人次数',width:240}]
const columns=keys.map(key=>definitions.find(column=>column.key===key)),settingsKey='finance-collection:'+props.module
const legacyKeys=keys.filter(key=>key!=='pricing')
const {selectedKeys,reset}=useTableColumns(settingsKey,columns,keys,{legacyDefaultKeys:[legacyKeys]})
const {orderedColumns,resetOrder,order,custom}=useTableColumnOrder(settingsKey,'main',columns)
if(custom.value&&JSON.stringify(order.value)===JSON.stringify([...legacyKeys,'pricing']))resetOrder()
const visibleColumns=computed(()=>orderedColumns.value.filter(column=>selectedKeys.value.includes(column.key)))
const fieldFilters=reactive({}),sort=ref({}),page=ref(1),pageSize=ref(20)
function resetFilters(){for(const key of Object.keys(fieldFilters))delete fieldFilters[key];sort.value={};page.value=1}
function resetColumns(){reset();resetOrder()}
function changeFilter({key,value}){fieldFilters[key]=value;page.value=1}
function changeSort(value){sort.value={prop:value.prop,order:value.order};page.value=1}
function moneySummary(context){
  const rows=filteredRows(context)
  return {module:financeSummaryModule(rows,props.module),clientId:financeClientId(rows),rows:auditMoneyRows(rows)}
}
function filteredRows(context){
  const ids=new Set(context.matchedClients.map(row=>row.id))
  return arrangeCollectionRows(props.rows.filter(row=>ids.has(row.customerId)).map(row=>({...row,followup:context.summary[row.customerId],followupKnown:context.summaryKnown})),fieldFilters,sort.value)
}
function pageRows(context){const rows=filteredRows(context);return rows.slice((page.value-1)*pageSize.value,page.value*pageSize.value)}
const client=row=>({id:row.customerId,short_name:row.customerName,client_short_name:row.customerName})
watch(()=>props.rows,()=>page.value=1)
</script>
<style scoped>.collection-table-settings{display:flex;justify-content:flex-end;margin:0 0 10px}.collection-person-count{display:inline-block;margin-right:12px}.el-pagination{margin-top:12px}</style>
