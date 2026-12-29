<template>
  <div class="statement-project-finance">
    <div class="statement-tree-actions"><span>已选 {{selectedCount}} 项；未勾选时使用全部筛选结果。</span><TableColumnSettings v-model="selectedKeys" :settings-key="module+'-statement-project-finance'" :columns="columns" @reset="resetColumns"/><el-button v-if="module!=='interpretation'" :type="expanded?'primary':undefined" :plain="expanded" :aria-pressed="expanded" @click="toggleExpand">{{expanded?'折叠子订单／子编号':'展开子订单／子编号'}}</el-button></div>
    <el-table data-native-table-scroll scrollbar-always-on ref="table" data-manual-tree-tools="true" :data="roots" row-key="id" border max-height="440"  @selection-change="selection">
      <el-table-column type="selection" width="44" :selectable="row=>!row.billed_by_parent"/>
      <el-table-column label="序号／账期" width="210"><template #default="{row,$index}"><span>{{$index+1}}</span><el-button v-if="row.children?.length" link @click="table?.toggleRowExpansion(row)">子订单 {{descendants(row)}}</el-button><ProjectBillingPeriods :value="row" :module="module" :editable="canWrite&&!row.billed_by_parent" @saved="emit('saved')"/></template></el-table-column>
      <el-table-column prop="order_no" v-if="isVisible('order_no')" label="订单号" min-width="170" sortable/>
      <el-table-column v-if="isVisible('client')" label="客户简称" min-width="190"><template #default="{row}"><ClientManagementLink :value="row.client_short_name||row.client_name" :row="row" show-sub-client/></template></el-table-column>
      <el-table-column v-if="isVisible('managers')" label="客户经理/项目登记经理" min-width="200"><template #default="{row}"><FinanceManagerRolesCell :row="row"/></template></el-table-column>
      <el-table-column prop="project_name" v-if="isVisible('project_name')" label="项目名称" min-width="240" sortable show-overflow-tooltip/>
      <el-table-column v-if="isVisible('direction')" :label="module==='development'?'项目子类型':module==='recruitment'?'外语/翻译方向':module==='annotation'?'语种':'口译方向'" min-width="180"><template #default="{row}">{{direction(row)}}</template></el-table-column>
      <el-table-column v-if="isVisible('status')" label="项目状态" min-width="125"><template #default="{row}">{{getProjectStatusLabel(module,row.project_status)}}</template></el-table-column>
      <el-table-column v-if="isVisible('pricing')" label="计价方式" min-width="145"><template #default="{row}"><span>{{pricingLabel(row)}}</span><el-button v-if="canWrite&&!row.billed_by_parent" link @click="openPrice(row)">调整计价方式</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('rates')" label="客户单价" min-width="300"><template #default="{row}"><BusinessInlineRates v-if="module!=='interpretation'&&row.payload" :row="row" :module="module" :state="inlineRates.stateFor(row)" :disabled="!canWrite" @commit="inlineRates.commit(row)" @reload="inlineRates.reload(row)" @candidates="openPrice(row)"/><template v-else><span v-if="row.price_aggregate">子订单汇总 · {{row.children?.length||0}} 项</span><div v-else v-for="(price,index) in row.price_lines||row.payload?.rates||[]" :key="index" class="statement-rate"><strong>{{price.direction||price.language_pair||'收费明细'}}</strong><span>{{taxPriceSummary(price.tax_prices||{},price.currency,price.unit,true,(value,key)=>formatFinanceTaxPrice(value,module,key,row))||`${price.currency||'CNY'} ${formatFinanceUnitPrice(price.amount,module,'待填写',row)} / ${price.unit||'单位待填'}`}}</span></div><InlineInterpretationRates v-if="module==='interpretation'&&canWrite&&row.ready" :row="row" @saved="emit('saved')"/><el-button v-else-if="canWrite" link type="primary" @click="openPrice(row)">＋ 单价／参考价／同步</el-button></template></template></el-table-column>
      <el-table-column v-if="isVisible('workload')" :label="module==='recruitment'?'人数':'工作量统计'" min-width="200"><template #default="{row}"><BusinessInlineRates v-if="module!=='interpretation'&&row.payload" field="quantity" :row="row" :module="module" :state="inlineRates.stateFor(row)" :disabled="!canWrite" @commit="inlineRates.commit(row)" @reload="inlineRates.reload(row)" @candidates="openPrice(row)"/><template v-else><div v-for="(rate,index) in row.payload?.rates||[]" :key="index">{{rate.quantity??'待填写'}} {{rate.unit||''}}</div><el-button v-if="canWrite" link @click="openPrice(row)">填写{{module==='recruitment'?'人数':'工作量'}}</el-button></template></template></el-table-column>
      <el-table-column v-if="isVisible('totals_excl_tax')||isVisible('totals_incl_tax')" label="总价／项目计费金额" min-width="230"><template #default="{row}"><FinanceAmountCell :client-id="row.client_id" :module="module" :discount-order="row" :excl="row.totals_excl_tax" :incl="row.totals_incl_tax" :project="row.billing_totals"/><el-button v-if="canWrite" link @click="openPrice(row)">折扣／调整后金额</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('mode')" label="结算模式" min-width="180"><template #default="{row}"><DispatchCycle v-if="row.dispatch_cycle" :cycle="row.dispatch_cycle"/><span v-else>{{row.billed_by_parent?'随母订单：':''}}{{modes[row.effective_settlement_mode||row.settlement_mode]||'未设置'}}</span><el-button v-if="canWrite&&!row.billed_by_parent" link @click="openPrice(row)">客户结算设置</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('documents')" label="客户单据" min-width="210"><template #default="{row}"><p>报价单：{{row.payload?.settlement?.quotation_required?'需':'无需'}}</p><p>对账单：{{row.payload?.settlement?.statement_required===false?'无需':'需'}}</p><p>发票：{{(row.invoice_required??row.payload?.settlement?.invoice_required)==null?'待判断':(row.invoice_required??row.payload?.settlement?.invoice_required)?'需':'无需'}}</p><el-button link @click="emit('invoice',row)">发票</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('notes')" label="内部/客户说明" min-width="240"><template #default="{row}"><FinanceNoteCell :row="row" :module="module" :editable="canWrite&&module!=='interpretation'" :save-field="(kind,value)=>saveNote(row,kind,value)" @saved="emit('saved')" @conflict="emit('saved')"/><el-button v-if="canWrite&&module==='interpretation'" link @click="openPrice(row)">编辑说明</el-button></template></el-table-column>
      <el-table-column v-if="isVisible('payment')" label="付款状态" min-width="130"><template #default="{row}"><IncomingStatus :row="row">{{({unrecorded:'未付款',deposit:'已付定金',partial:'部分已付款',full:'已付全款'})[row.payload?.settlement?.payment_status]||'未付款'}}</IncomingStatus></template></el-table-column><el-table-column v-if="isVisible('received')" label="实收金额" min-width="170"><template #default="{row}">{{money(row,row.received_totals)}}</template></el-table-column><el-table-column v-if="isVisible('difference')" label="付款差额（实收－应收）" min-width="170"><template #default="{row}">{{formatFinanceGapMoney(row.payment_difference,module,'待填写',row)}}</template></el-table-column><el-table-column label="详情" width="100" fixed="right"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" :title="row.order_no+' 财务详情'"><div class="statement-project-details"><el-descriptions :column="2" border size="small"><el-descriptions-item label="订单号">{{row.order_no}}</el-descriptions-item><el-descriptions-item label="结算模式">{{modes[row.settlement_mode]}}</el-descriptions-item><el-descriptions-item label="计费金额">{{money(row,row.billing_totals)}}</el-descriptions-item><el-descriptions-item label="已收金额">{{money(row,row.received_totals)}}</el-descriptions-item></el-descriptions></div><template #reference><el-button link>查看详情</el-button></template></el-popover></template></el-table-column>
      <el-table-column label="操作" width="170" fixed="right"><template #default="{row}"><span v-if="(row.effective_settlement_mode||row.settlement_mode)==='special'">特殊结算</span><template v-else><el-button link type="primary" @click="openPrice(row)">价格与付款</el-button><el-button link type="primary" @click="emit('invoice',row)">发票</el-button></template></template></el-table-column>
    </el-table>
    <InterpretationFinanceEditor v-if="module==='interpretation'" ref="oralEditor" :target-id="priceId" :can-write="canWrite" hide-trigger @saved="emit('saved')"/>
    <BusinessEditor v-else-if="priceRow" editor-only :module-override="module" :editor-row="priceRow" @saved="emit('saved')"/>
  </div>
</template>
<script setup>
import DispatchCycle from '@/components/common/DispatchCycle.vue'
import IncomingStatus from './IncomingStatus.vue'
import BusinessInlineRates from './BusinessInlineRates.vue'
import FinanceManagerRolesCell from './FinanceManagerRolesCell.vue'
import {useBusinessInlineRates} from '@/composables/useBusinessInlineRates'
import FinanceAmountCell from '@/components/common/FinanceAmountCell.vue'
import {computed,defineAsyncComponent,nextTick,ref} from 'vue'
import TableColumnSettings from './TableColumnSettings.vue'
import {useTableColumns} from '@/composables/useTableColumns'
import api from '@/api'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {formatFinanceMoney,formatFinanceUnitPrice,formatFinanceTaxPrice} from '@/utils/financeAmountDisplay'
import {formatFinanceGapMoney} from '@/utils/financeGap'
import {taxPriceSummary} from '@/utils/taxPrices'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import ClientManagementLink from './ClientManagementLink.vue'
import FinanceNoteCell from './FinanceNoteCell.vue'
import InlineInterpretationRates from './InlineInterpretationRates.vue'
import InterpretationFinanceEditor from './InterpretationFinanceEditor.vue'
const BusinessEditor=defineAsyncComponent(()=>import('@/views/project/BusinessFinance.vue'))
const props=defineProps({rows:{type:Array,default:()=>[]},module:String,canWrite:Boolean})
const columns=[{key:"managers",label:"客户经理/项目登记经理"},{key:"direction",label:"方向/语种"},{key:"workload",label:props.module==='recruitment'?'人数':'工作量统计'},{"key": "order_no", "label": "订单号"}, {"key": "project_name", "label": "项目名称"}, {"key": "client", "label": "客户简称"}, {"key": "status", "label": "项目状态"}, {"key": "pricing", "label": "计价方式"}, {"key": "rates", "label": props.module==='recruitment'?'单价／人数':'单价／工作量'}, {"key": "mode", "label": "结算模式"}, {"key": "documents", "label": "报价单／对账单／发票"}, {"key": "notes", "label": "说明"}, {"key": "totals_excl_tax", "label": "总价／项目计费金额"}, {"key": "payment", "label": "付款状态"}, {"key": "received", "label": "实收金额"}, {"key": "difference", "label": "付款差额"}]
const {selectedKeys,isVisible,reset:resetColumns}=useTableColumns(props.module+'-statement-project-finance',columns,columns.map(item=>item.key),{keyAliases:{totals_incl_tax:'totals_excl_tax'}})
const amountColumns=computed(()=>[['totals_excl_tax','不含税总价'],['totals_incl_tax','含税总价']].filter(([key])=>isVisible(key)))
const emit=defineEmits(['selection-change','saved','invoice'])
const table=ref(),priceId=ref(''),priceRow=ref(null),oralEditor=ref(),selectedCount=ref(0),expanded=ref(false)
const roots=computed(()=>{const children=new Set();const collect=rows=>{for(const row of rows){for(const child of row.children||[])children.add(child.id);collect(row.children||[])}};collect(props.rows);return props.rows.filter(row=>!children.has(row.id))})
const inlineRates=useBusinessInlineRates(computed(()=>props.module),()=>emit('saved'))
function descendants(row){return (row.children||[]).reduce((sum,child)=>sum+1+descendants(child),0)}
function direction(row){if(props.module==='development')return row.project_subtype||'—';const values=row.directions||row.languages||[];return values.map(value=>typeof value==='string'?value:value.label||value.name||[value.source_language,value.target_language].filter(Boolean).join(' → ')).filter(Boolean).join('；')||row.language_pair||'—'}
const money=(row,value)=>formatFinanceMoney(value,props.module,'待填写',row)
function pricingLabel(row){return row.price_aggregate?'子订单汇总':props.module==='recruitment'?(row.payload?.salary_pricing?'薪资倍数':'固定金额'):row.pricing_mode==='fixed'||row.payload?.settlement?.pricing_mode==='fixed'?'固定收费':'工作量'}
function selection(rows){const ids=[...new Set(rows.map(row=>row.id))];selectedCount.value=ids.length;emit('selection-change',ids)}
function expand(value){expanded.value=!!value;const visit=rows=>{for(const row of rows){table.value?.toggleRowExpansion(row,value);visit(row.children||[])}};visit(roots.value)}
function toggleExpand(){expand(!expanded.value)}
async function openPrice(row){if(props.module==='interpretation'){priceId.value=row.id;await nextTick();oralEditor.value?.open()}else priceRow.value={id:row.id}}
async function saveNote(row,kind,value){const result=await api.patch(`/business-finance/${props.module}/project/${row.id}/notes`,{revision:row.revision,[kind==='internal'?'explanation':'customer_explanation']:value});Object.assign(row,result);return result}
</script>
<style scoped>.statement-tree-actions{display:flex;gap:10px;align-items:center;justify-content:flex-end;flex-wrap:wrap;margin:12px 0}.statement-tree-actions>span{margin-right:auto;font-size:12px}.statement-rate{display:grid;gap:4px;margin-bottom:8px;white-space:pre-wrap}.statement-project-details{max-height:560px;overflow:auto}.el-button{white-space:normal}p{margin:3px 0}.statement-project-finance :deep(.el-table__cell){vertical-align:top}</style>
