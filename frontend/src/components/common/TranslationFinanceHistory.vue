<template>
  <section v-loading="loading" class="translation-finance-history">
    <CollapsibleHint><p>记录工作量统计、单价、调整后总价及下级继承导致的金额变化，保留修改人、时间和前后内容。从本功能启用后开始记录。</p></CollapsibleHint>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-collapse><el-collapse-item v-for="event in items" :key="event.id" :title="`${event.orderNo} · ${event.after?.wordCountSource === 'simple_requirement' ? '简单需求新增工作量 · ' : ''}${event.actorName} · ${formatTime(event.createdAt)}`"><p v-if="event.after?.wordCountSource === 'simple_requirement'">来源：简单需求新增工作量；本次增加：{{formatWordCountMatrix(event.after.wordCountAdditions)}}</p><div v-if="event.after?.syncOperation" class="finance-sync-history"><p>{{event.after.syncOperation.type === 'project_child_prices' ? '本订单子订单单价同步' : '同月单价同步'}} · 第 {{event.after.syncOperation.count}} 次<span v-if="event.after.syncOperation.billingMonth"> · {{event.after.syncOperation.billingMonth}}</span></p><p>同步订单：{{event.after.syncOperation.targets.join('、')}}</p><p v-for="(price,index) in event.after.syncOperation.prices" :key="index">{{price.languagePair}} · {{price.currency}} {{formatFinanceUnitPrice(price.amount)}} / {{price.unitSize}} · {{metricLabel(price.metric)}}</p><p>本次仅同步目标订单，来源订单未保存内容仍保留在编辑窗口。</p></div><div v-else-if="event.after?.wordCountCells" class="finance-history-comparison">
  <div v-for="[label,data] in [['修改前',event.before],['修改后',event.after]]" :key="label">
    <strong>{{label}} · 工作量统计</strong>
    <p v-for="cell in data.wordCountCells" :key="cell.dimension + cell.metricType">{{wordCountDimensionLabels[cell.dimension]}} · {{wordCountMetricLabels[cell.metricType]}}：{{cell.value ?? '未填写'}}</p>
  </div>
</div><div v-else-if="event.after && Object.hasOwn(event.after,'documentConsistencyReview')" class="finance-history-comparison"><div v-for="[label,data] in [['修改前',event.before],['修改后',event.after]]" :key="label"><strong>{{label}} · 单据与计费口径核对</strong><p>{{data.documentConsistencyReview?.reason || '无保留差异的记录'}}</p></div></div><div v-else class="finance-history-comparison"><div v-for="[label,data] in [['修改前',event.before],['修改后',event.after]]" :key="label"><strong>{{label}}</strong><p>{{data.projectName||event.projectName}}</p><p v-for="(price,index) in data.prices||[]" :key="price.id||index">{{price.languagePair}}：{{price.currency}} {{formatFinanceUnitPrice(price.amount)}} / {{price.unitSize}} · {{metricLabel(price.metric)}}</p><p v-if="!data.prices?.length">暂无单价</p><p>调整后总价：{{data.adjustedTotal==null?'未手动调整':formatFinanceAmount(data.adjustedTotal)}}</p><p>总价汇总：{{amounts(data.totals)}}</p><p>调整后汇总：{{amounts(data.adjustedTotals)}}</p><p>计费口径：{{({incl_tax:'含税',excl_tax:'不含税',mixed:'按子订单口径汇总'})[data.effectiveBillingTaxMode]||'自动选择'}}</p><p>项目计费金额：{{amounts(data.billingTotals)}}</p><p>说明：{{data.explanation||'-'}}</p><template v-if="data.documentNotes"><p>报价单说明：{{data.documentNotes.quotation||'-'}}</p><p>对账单说明：{{data.documentNotes.statement||'-'}}</p><p>发票说明：{{data.documentNotes.invoice||'-'}}</p></template><template v-if="data.invoiceData"><p>发票状态：{{invoiceStatusLabels[data.invoiceData.invoiceStatus]||'未开票'}}</p><ScreenshotText :text="data.invoiceData.proofs||''" /></template></div></div></el-collapse-item></el-collapse>
    <el-empty v-if="!items.length&&!loading&&!error" description="暂无修改记录" :image-size="45" />
    <el-pagination v-model:current-page="page" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="total" layout="sizes, total, prev, pager, next" @current-change="load"  @size-change="page=1;load()"/>
  </section>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

const listPageSize = ref(10)
import {ref,watch,onBeforeUnmount} from 'vue'
import ScreenshotText from './ScreenshotText.vue'
import {invoiceStatusLabels} from '@/utils/documentRequirements'
import {getTranslationFinanceHistory} from '@/api/translationCustomerFinance'
import {formatBusinessDateTime as formatTime} from '@/utils/dateTime'
import {basisLabel} from '@/utils/translationQuantityBasis'
import {WORD_COUNT_METRICS,formatWordCountMatrix} from '@/utils/wordCountMatrix'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {financeFormatter} from '@/utils/financeAmountDisplay'
const {formatFinanceAmount,formatFinanceUnitPrice}=financeFormatter(()=>props.clientId)
const props=defineProps({clientId:[String,Number],projectId:{type:String,required:true},orderId:{type:String,default:''}})
const items=ref([]),page=ref(1),total=ref(0),loading=ref(false),error=ref('')
let sequence=0,controller
const metricLabel=basisLabel
const wordCountDimensionLabels={company:'我司统计',customer:'客户统计',preliminary:'预统计',translatorEstimate:'译员预定（项目预估）',translator_estimate:'译员预定（项目预估）'}
const wordCountMetricLabels=Object.fromEntries(WORD_COUNT_METRICS.map(metric=>[metric.key,metric.label]))
const amounts=values=>Object.entries(values||{}).map(([currency,value])=>`${currency} ${formatFinanceAmount(value)}`).join('；')||'-'
async function load(){const current=++sequence;controller?.abort();controller=new AbortController();loading.value=true;error.value='';try{const data=await getTranslationFinanceHistory(props.projectId,{order_id:props.orderId||undefined,page:page.value,page_size:listPageSize.value},{signal:controller.signal});if(current===sequence){items.value=data.items||[];total.value=data.total||0;if(data.ready===false)error.value='修改记录存储尚未初始化'}}catch(e){if(current===sequence&&e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'修改记录加载失败')}finally{if(current===sequence)loading.value=false}}
watch(()=>[props.projectId,props.orderId],()=>{page.value=1;load()},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>
.translation-finance-history>p{font-size:12px;color:#64748b}.finance-history-comparison{display:grid;grid-template-columns:1fr 1fr;gap:16px;white-space:pre-wrap;overflow-wrap:anywhere}.finance-history-comparison>div{padding:12px;background:#f8fafc;border:1px solid #dbe3ec;border-radius:6px}.el-pagination{margin-top:12px}@media(max-width:700px){.finance-history-comparison{grid-template-columns:1fr}}
</style>
