<template>
  <div style="min-width:0">
  <LedgerColumnTools v-if="!customOperations" v-model:folded="folded" :columns="columns" :mode="collection?'collection':'audit'"/>
  <el-table :data="rows" row-key="id" border max-height="560" class="finance-audit-table" :span-method="span" :cell-style="cellBorder" @sort-change="emit('sort',$event)" :row-class-name="({row})=>row.customerStart?'audit-customer-start':'audit-customer-continuation'">
    <el-table-column type="index" label="序号" width="85" fixed="left" :index="index=>offset+index+1"><template #header><slot name="index-header">序号</slot></template><template #default="{row,$index}"><slot name="index" :row="row" :index="offset+$index+1">{{offset+$index+1}}</slot></template></el-table-column>
    <el-table-column v-if="module==='all'" label="项目类型" width="105"><template #default="{row}">{{ledgerTypes[row.module]}}</template></el-table-column>
    <OrderedTableColumns :settings-key="settingsKey" preserve-fixed>
    <el-table-column v-for="column in columns" :key="column.key" :prop="column.key" :label="column.label"
      :class-name="folded.has(column.key)?'ledger-folded':''" :min-width="folded.has(column.key)?Math.max(70,Math.round(column.width/3)):column.width" sortable="custom">
      <template #header><ConfiguredColumnHeaderFilter :model-value="columnFilters[column.key]" :definition="filterDefinition(column)" @update:model-value="emit('filter',{key:column.key,value:$event})">
        <template v-if="!customOperations" #label><LedgerColumnLabel :column="column" :folded="folded.has(column.key)" @toggle="folded=toggleLedgerColumns(folded,[column.key])"/></template>
      </ConfiguredColumnHeaderFilter></template>
      <template #default="{row,$index}">
        <!-- Element Plus 注册列时会用空行和 -1 探测插槽。 -->
        <template v-if="$index===-1"></template>
        <button v-else-if="folded.has(column.key)" type="button" class="ledger-fold-preview"
          :title="column.label+' · '+preview(row,column.key)+'（点击展开）'" @click.stop="folded.delete(column.key)">{{preview(row,column.key)}}</button>
        <slot v-else-if="column.key==='followupCount'||column.key==='followupPeople'" :name="column.key" :row="row"/>
        <span v-else-if="column.key==='customer'">{{row.customerName}}</span>
        <div v-else-if="column.key==='subClient'"><slot name="sub-client" :row="row"><div v-for="child in row.subClients" :key="child.id">{{child.name}}</div><span v-if="!row.subClients.length">-</span></slot></div>
        <template v-else-if="column.key==='pricing'">{{row.pricingModes.map(mode=>row.module==='recruitment'&&['metric','workload'].includes(mode)?'按人数':pricing[mode]||mode).join('／')}} · <DispatchCycle v-if="row.unit.dispatch_cycle" :cycle="row.unit.dispatch_cycle"/><template v-else>{{row.methods.map(mode=>modes[mode]||mode).join('／')}}</template></template>
        <div v-else-if="column.key==='settlement'" class="audit-settlement">
          <el-button v-if="row.type==='statement'" link type="primary" @click="emit('statement',statementTarget(row))">{{row.label}}</el-button>
          <template v-else-if="row.type==='merged'">
            <el-button link type="primary" :aria-expanded="!!expanded[row.id]" @click="expanded[row.id]=!expanded[row.id]">{{row.methods.includes('sub_client')?'子客户合并结算项目':'多单合并结算项目'}}（{{row.projects.length}}）</el-button>
            <div v-if="expanded[row.id]" class="audit-projects"><template v-for="project in row.projects" :key="project.id"><span v-if="customOperations">{{project.orderNo}} · {{project.projectName}}</span><el-button v-else link type="primary" @click="emit('price',project)">{{project.projectName}}</el-button></template></div>
          </template>
          <template v-else-if="row.type==='unbilled'">
            <div class="audit-unbilled">未在任何有效对账单内</div>
            <div class="audit-projects"><template v-for="project in expanded[row.id]?row.projects:row.projects.slice(0,2)" :key="project.id"><span v-if="customOperations">{{project.orderNo}} · {{project.projectName}}</span><el-button v-else link type="primary" @click="emit('price',project)">{{project.projectName}}</el-button></template></div>
            <el-button v-if="row.projects.length>2" link @click="expanded[row.id]=!expanded[row.id]">{{expanded[row.id]?'收起':'展开其余 '+(row.projects.length-2)+' 个项目'}}</el-button>
          </template>
          <span v-else-if="customOperations">{{row.projects[0].orderNo}} · {{row.projects[0].projectName}}</span><el-button v-else link type="primary" @click="emit('price',row.projects[0])">{{row.projects[0].projectName}}</el-button>
          <FinancePageSplitHint :row="row" />
        </div>
        <template v-else-if="column.key==='amount'"><slot name="amount" :row="row"><template v-if="row.methods.includes('special')||row.unit.mode==='special'||row.unit.invoice_scope==='special'"><strong>实际结算金额</strong><div>{{Object.keys(row.amounts).length?money(row,row.amounts):'待结算'}}</div></template><FinanceAmountCell v-else :module="row.module||module" :client-id="row.customerId" project-label="应收金额" :excl="row.excl" :incl="row.incl" :project="row.amounts"/></slot><small v-if="row.type==='statement'&&row.subClients.length>1" class="audit-secondary">整份对账单金额，仅列一次</small></template>
        <template v-else-if="column.key==='paymentStatus'">
          <strong v-if="row.units?.length>1&&row.units.some(possibleDepositRefund)" style="color:var(--el-color-danger)">{{auditPaymentStatus(row)}}</strong>
          <IncomingStatus v-else :row="row.unit">{{auditPaymentStatus(row)||'-'}}</IncomingStatus>
        </template>
        <span v-else-if="column.key==='received'">{{money(row,row.received)}}<br/><small>待收金额　{{formatFinanceGapMoney(auditOutstanding(row),row.module||module,'待补',row.customerId,'total','实际待收')}}</small></span>
        <span v-else-if="column.key==='difference'">{{formatFinanceGapMoney(row.difference,row.module||module,'待补',row.customerId)}}</span>
        <span v-else-if="column.key==='manager'">{{[...new Set(row.projects.flatMap(project=>project.clientPrimaryManagerNames||[]).filter(Boolean))].join('、')||'未分配'}}</span>
        <span v-else-if="column.key==='period'">{{periods(row)}}</span>
        <span v-else-if="column.key==='filled'">{{(row.module||module)==='recruitment'?'人数':'工作量'}}：{{row.projects.every(project=>project.wordCountFilled)?'已填':'未填'}} · 单价：{{row.projects.every(project=>project.unitPriceFilled)?'已填':'未填'}}</span>
        <div v-else-if="column.key==='rebate'&&(row.module||module)==='translation'"><div v-for="unit in row.units" :key="unit.id"><LedgerRebate :row="unit" :can-write="canWrite" @saved="value=>unit.ledgerRebate=value"/></div></div>
        <FinanceNotesList v-else-if="column.key==='notes'" :rows="auditNoteRows(row)" :module="row.module||module"/>
        <span v-else-if="column.key==='invoice'">{{invoiceStatusLabels[get(row.unit,'invoiceStatus')]||'-'}}</span>
        <span v-else-if="column.key==='profit'">待开发</span><span v-else>-</span>
      </template>
    </el-table-column>
    </OrderedTableColumns>
    <slot name="operations"/>
    <el-table-column v-if="!collection&&!customOperations" label="操作" fixed="right" width="130"><template #default="{row}"><el-button v-if="row.methods.includes('special')" link type="primary" @click="emit('statement',statementTarget(row))">特殊结算</el-button><el-button v-else link type="primary" @click="emit('price',row.projects[0])">价格与付款</el-button></template></el-table-column>
    <el-table-column v-if="!collection&&!customOperations" label="详情" fixed="right" width="100"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" :title="row.customerName+'详情'"><template #reference><el-button link>查看详情</el-button></template><div class="audit-details"><el-descriptions :column="2" border size="small"><el-descriptions-item label="客户">{{row.customerName}}</el-descriptions-item><el-descriptions-item label="子客户">{{row.subClients.map(child=>child.name).join('、')||'-'}}</el-descriptions-item><el-descriptions-item label="对账单/合并/项目">{{row.label}}</el-descriptions-item><el-descriptions-item label="项目计费金额">{{money(row,row.amounts)}}</el-descriptions-item></el-descriptions><div v-for="project in row.projects" :key="project.id" class="audit-detail-project"><span>{{project.orderNo}} · </span><el-button link type="primary" @click="emit('price',project)">{{project.projectName}}</el-button></div></div></el-popover></template></el-table-column>
  </el-table>
  </div>
</template>
<script setup>
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import {formatFinanceGapMoney} from '@/utils/financeGap'
import IncomingStatus from '@/components/common/IncomingStatus.vue'
import {ledgerTypes} from '@/utils/ledgerTypes'
import FinancePageSplitHint from './FinancePageSplitHint.vue'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import {invoiceStatusLabels} from '@/utils/documentRequirements'
import {computed,reactive,ref} from 'vue'
import {auditFieldValue} from '@/utils/financeAuditRows'
import {toggleLedgerColumns} from '@/utils/ledgerColumnLayout'
import LedgerColumnTools from './LedgerColumnTools.vue'
import LedgerColumnLabel from './LedgerColumnLabel.vue'
const folded=ref(new Set())
import {auditPaymentStatus,auditNoteRows,auditCustomerSpans,auditSubClientSpans,auditOutstanding} from '@/utils/financeAuditRows'
import {financeCustomerCellBorder} from '@/utils/financeCustomerBorders'
import {settlementModeLabels as modes} from '@/utils/settlementModes'
import {paymentStatusFilterOptions,possibleDepositRefund} from '@/utils/paymentConfirmation'

import LedgerRebate from './LedgerRebate.vue'
import OrderedTableColumns from './OrderedTableColumns.vue'
import FinanceNotesList from './FinanceNotesList.vue'
import ConfiguredColumnHeaderFilter from './ConfiguredColumnHeaderFilter.vue'
const props=defineProps({rows:{type:Array,default:()=>[]},columns:{type:Array,default:()=>[]},module:{type:String,default:'translation'},canWrite:Boolean,collection:Boolean,customOperations:Boolean,offset:{type:Number,default:0},settingsKey:{type:String,required:true},columnFilters:{type:Object,default:()=>({})}})
const emit=defineEmits(['price','statement','filter','sort'])
function filterDefinition(column){
  return column.key==='paymentStatus'
    ? {...column,type:'select',multiple:true,options:paymentStatusFilterOptions}
    : {...column,type:'text'}
}
const expanded=reactive({})
const pricing=computed(()=>({fixed:'固定收费',metric:props.module==='recruitment'?'按人数':'按工作量',workload:props.module==='recruitment'?'按人数':'按工作量',aggregate:'子订单汇总'}))
const get=(row,key)=>row[key]??row[key.replace(/[A-Z]/g,letter=>'_'+letter.toLowerCase())]
const money=(row,values)=>formatFinanceMoney(values,row.module||props.module,'待补',row.customerId)
function preview(row,key){
  if(key==='amount')return money(row,row.amounts)
  if(key==='received')return money(row,row.received)+' · 待收 '+formatFinanceGapMoney(auditOutstanding(row),row.module||props.module,'待补',row.customerId,'total','实际待收')
  if(key==='difference')return formatFinanceGapMoney(row.difference,row.module||props.module,'待补',row.customerId)
  if(key==='invoice')return invoiceStatusLabels[get(row.unit,'invoiceStatus')]||'—'
  if(key==='period')return periods(row)
  if(key.startsWith('followup')&&!row.followupKnown)return '待核对'
  return String(auditFieldValue(row,key)).trim()||(key==='manager'?'未分配':'—')
}
const customerSpans=computed(()=>auditCustomerSpans(props.rows))
const subClientSpans=computed(()=>auditSubClientSpans(props.rows))
function span({rowIndex,column}){const count=column.property==='customer'?customerSpans.value[rowIndex]:!props.collection&&column.property==='subClient'?subClientSpans.value[rowIndex]:1;return count?[count,1]:[0,0]}
function cellBorder(context){return financeCustomerCellBorder(props.rows,context.rowIndex,span(context)[0])}
function periods(row){return [...new Set(row.projects.map(project=>{const value=project.secondBillingPeriod||project.firstBillingPeriod;return value?.month?`${value.month} · ${value.number?'第'+value.number+'期':'未分账期'}`:'-'}))].join('、')}
function statementTarget(row){const first=row.projects[0];return {...first,module:row.module,invoiceScope:row.unit.invoice_scope||'standard',id:first.id,statementBoardId:row.boardId,billingMonth:row.months[0]||first.billingMonth,statementStatus:[{boardId:row.boardId,clientId:row.customerId,months:row.months}],statement_board_id:row.boardId,statementBoardClientId:row.customerId,auditStatementMode:get(row.unit,'paymentMethod')||row.unit.mode||first.paymentMethod,client_id:row.customerId,order_no:first.orderNo}}
</script>
<style scoped>
.audit-projects{display:flex;flex-direction:column;align-items:flex-start;gap:6px;margin-top:6px}.audit-projects .el-button+.el-button{margin-left:0}.audit-settlement .el-button{white-space:normal;text-align:left;line-height:1.6;height:auto}.audit-secondary{display:block;color:var(--el-text-color-secondary);font-size:12px}.audit-unbilled{color:#b45309;font-size:12px}.audit-details{max-height:560px;overflow:auto;overflow-wrap:anywhere}.audit-detail-project{margin-top:8px;overflow-wrap:anywhere}
.finance-audit-table :deep(td.el-table__cell){vertical-align:top}.finance-audit-table :deep(.cell){white-space:normal;overflow-wrap:anywhere}
</style>
