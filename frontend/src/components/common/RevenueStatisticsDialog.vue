<template>
  <DraggableFormDialog :model-value="modelValue" help-scope="module" class="revenue-statistics-dialog" width="min(1320px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close :close-on-click-modal="false" @update:model-value="$emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="营收统计" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div ref="body">
      <AppForm data-auto-draft="off" :model="filters" inline class="revenue-query" @submit.prevent="search">
        <el-form-item label="项目类型"><el-select v-model="filters.projectType" style="width:110px" @change="changeProjectType"><el-option v-for="item in projectTypes" :key="item.value" :value="item.value" :label="item.label" /></el-select></el-form-item>
        <el-form-item label="统计周期"><el-select v-model="filters.period" style="width:130px" @change="search"><el-option v-for="item in revenuePeriods" :key="item.value" :value="item.value" :label="item.label" /></el-select></el-form-item>
        <el-form-item label="所属日期"><el-date-picker v-model="filters.anchor" :disabled="filters.period==='all'" type="date" value-format="YYYY-MM-DD" :clearable="false" style="width:150px" @change="search" /></el-form-item>
        <el-form-item label="币种"><el-select v-model="filters.currency" style="width:150px" @change="search"><el-option label="全部货币" value="ALL" /><el-option v-for="currency in currencies" :key="currency" :value="currency" :label="currency" /></el-select></el-form-item>
        <el-form-item label="收款状态"><el-select v-model="filters.paymentStatus" aria-label="营收收款状态" style="width:235px" @change="search"><el-option label="全部" value="all"/><el-option label="已收款（含部分）" value="paid"/><el-option label="已收款（不含部分）" value="full"/><el-option v-bind="fullDepositRefundOption"/><el-option label="未收款" value="unpaid"/></el-select></el-form-item>
        <el-form-item label="客户经理">
          <FinanceManagerFilterButton scope-key="revenue" v-model="filters.managers" @change="changeManagers"/>
        </el-form-item>
        <el-form-item><el-button :loading="loading" @click="search">查询</el-button><el-button @click="reset">重置</el-button><AdvancedFilterPopover v-model:visible="advancedVisible" :count="advancedCount" @clear="clearRanges" @reset="reset">
          <AppForm data-auto-draft="off" :model="filters" label-position="top" @submit.prevent="search">
            <div class="revenue-range-grid"><el-form-item label="排名区间"><div class="revenue-range"><el-input-number v-model="filters.rankMin" :min="1" :precision="0" :controls="false" placeholder="起始名次" aria-label="起始名次" @change="search" /><span>至</span><el-input-number v-model="filters.rankMax" :min="1" :precision="0" :controls="false" placeholder="结束名次" aria-label="结束名次" @change="search" /></div></el-form-item>
            <el-form-item :label="`金额范围（${filters.currency==='ALL'?(activeCurrency==='SUMMARY'?'CNY（汇总）':'各币种分别筛选'):filters.currency}）`"><div class="revenue-range"><el-input-number v-model="filters.amountMin" :precision="2" :controls="false" placeholder="最低金额" aria-label="最低金额" @change="search" /><span>至</span><el-input-number v-model="filters.amountMax" :precision="2" :controls="false" placeholder="最高金额" aria-label="最高金额" @change="search" /></div></el-form-item></div>
            <CollapsibleHint><p class="revenue-help">区间包含两端；起止值倒序时自动按大小归一。排名、金额条件同时生效。</p></CollapsibleHint>
          </AppForm>
        </AdvancedFilterPopover></el-form-item>
      </AppForm>
      <CollapsibleHint><p class="revenue-help">收款状态按项目当前登记情况筛选，普通结算汇总财务主表的项目金额。按订单日期归属；无法识别订单日期时采用项目已有业务日期。周为周一至周日；按完整自然周期比较，当前周期可能尚未结束。币种分别统计。母单已汇总子单时只计一次，特殊结算采用有效对账单的实际结算金额，待结算项目暂不计入营收，不再检查单价和工作量明细。</p></CollapsibleHint>
      <details class="revenue-shortcut-section">
        <summary>排名与金额快捷筛选</summary>
        <div class="revenue-shortcuts">
          <span>排名快捷：</span>
          <el-button v-for="item in rankShortcuts" :key="item.label" size="small" :aria-pressed="activeRankShortcut === item" @click="chooseShortcut('rank',item)">{{item.label}}</el-button>
          <el-button size="small" @click="clearRank">不限排名</el-button>
        </div>
        <div class="revenue-shortcuts">
          <span>金额快捷：</span>
          <el-button v-for="item in amountShortcuts" :key="item.min" class="revenue-amount-shortcut"
            :aria-pressed="activeAmountShortcut === item" @click="chooseShortcut('amount',item)">
            <span class="revenue-amount-shortcut-content">
              <strong>{{ item.max == null ? `${item.min}以上` : `${item.min}–${item.max}` }}</strong>
              <span>{{ item.customers }} 位客户 · {{ amountShare(item.customers) }}</span>
            </span>
          </el-button>
          <el-button size="small" @click="clearAmount">不限金额</el-button>
        </div>
        <p v-if="data?.amount_shortcut_total != null" class="revenue-help">
          占比按当前查询范围内参与排名的 {{ data.amount_shortcut_total }} 位客户计算，金额档位包含两端。
        </p>
      </details>
      <p v-if="rangeLabel" class="revenue-help">已选：{{rangeLabel}} <el-button link @click="clearRanges">清空区间条件</el-button></p>
      <el-alert v-if="error" :title="data ? `${error}，当前显示上次查询结果` : error" type="error" :closable="false">
        <el-button link @click="load()">重新查询</el-button>
      </el-alert>
      <div v-loading="loading && !!data" :aria-busy="loading">
        <div v-if="loading && !data" class="revenue-initial-loading" role="status">
          <p>正在汇总营收数据…</p>
          <el-skeleton :rows="4" animated />
        </div>
        <template v-if="data">
          <section v-if="currencyReports.length" class="revenue-currency-reports">
            <p class="revenue-help">原币选项卡分别统计；“汇总”包含人民币及外币折合人民币。排名、金额筛选及同比环比采用当前选项卡的币种口径。</p>
            <el-table :data="currencyReports" border size="small"><el-table-column prop="currency" label="币种" width="100" /><el-table-column label="本期营收"><template #default="{row}">{{row.currency}} {{revenueAmount(row.overall.amount,row.overall)}}</template></el-table-column><el-table-column prop="overall.customers" label="有计费金额客户数" /></el-table>
            <el-tabs v-model="activeCurrency" @tab-change="changeCurrencyReport"><el-tab-pane v-if="response.summary_report" name="SUMMARY" label="汇总" /><el-tab-pane v-for="report in currencyReports" :key="report.currency" :name="report.currency" :label="report.currency" /></el-tabs>
          </section>
          <StatisticsExchangeRates v-if="data.exchange_rates" :settings="data.exchange_rates" :currencies="data.currencies" />
          <el-alert v-if="data.conversion_error" type="warning" :closable="false" :title="data.conversion_error+'；汇总暂不可用，请补齐汇率后重新查询'" />
          <template v-else>
          <h4 class="revenue-period">{{data.period.label}} · {{data.period.start}} 至 {{data.period.end}} <el-tag v-if="data.partial_period" type="warning" size="small">周期未结束</el-tag></h4>
          <div class="revenue-cards"><div><small>总营收 · {{data.currency}}</small><strong>{{revenueAmount(data.overall.amount,data.overall)}}</strong><span>{{data.overall.customers}} 个有计费金额客户</span></div><div><small>同比 · {{data.last_year?.label||'无可比周期'}}</small><strong>{{revenueChange(data.overall.yoy)}}</strong><span>基期 {{revenueAmount(data.overall.yoy.amount,data.overall.yoy)}} · 增减 {{revenueDifference(data.overall.yoy)}}</span></div><div><small>环比 · {{data.previous?.label||'无可比周期'}}</small><strong>{{revenueChange(data.overall.mom)}}</strong><span>基期 {{revenueAmount(data.overall.mom.amount,data.overall.mom)}} · 增减 {{revenueDifference(data.overall.mom)}}</span></div></div>
          <section v-if="data.project_type_totals" class="revenue-project-comparison" aria-label="本期项目对比">
            <h3>本期项目对比</h3>
            <el-table :data="data.project_type_totals" row-key="module" border size="small">
              <el-table-column label="项目类型" min-width="105">
                <template #default="{row}">{{ projectTypes.find(type => type.value === row.module)?.label }}</template>
              </el-table-column>
              <el-table-column prop="customers" label="客户数" min-width="90" align="right" />
              <el-table-column prop="orders" label="订单数" min-width="90" align="right" />
              <el-table-column :label="`总金额（${data.currency}）`" min-width="125" align="right">
                <template #default="{row}">{{ revenueAmount(row.amount,row) }}</template>
              </el-table-column>
            </el-table>
            <CollapsibleHint><p class="revenue-help">客户数按类型去重，仅统计已关联客户。订单数含待补订单，母子订单按母单计数。总金额按所选币种及客户统计口径汇总。</p></CollapsibleHint>
          </section>
          <CollapsibleHint v-if="data.undated_included"><el-alert  type="info" :closable="false" :title="`历史全部范围已计入 ${data.undated_included} 个无可用日期的项目。`" /></CollapsibleHint>
          <el-alert v-if="data.overall.missing||data.missing_date||data.fallback_date" type="warning" :closable="false" :title="`本期 ${data.overall.missing} 个项目金额待补；范围内 ${data.fallback_date} 个项目采用备用业务日期，另有 ${data.missing_date} 个项目无可用日期而未计入。金额待补时统计可能不完整。`" />
          <details class="revenue-ranking-region" :open="sections.ranking" @toggle="toggleSection('ranking',$event)"><summary @click.prevent="setSection('ranking',!sections.ranking)">客户营收排名 / 周期趋势与客户跟踪</summary>
          <el-tabs v-if="sections.ranking" v-model="activeTab" @tab-change="changeRevenueTab">
            <el-tab-pane label="客户营收排名" name="ranking">
              <div class="revenue-ranking-toolbar"><el-input v-model="filters.keyword" clearable placeholder="客户全称或简称，多关键词搜索" style="width:290px;max-width:100%" @input="queueSearch" @keyup.enter="search" /><span>匹配 {{data.total}} / {{data.ranked_customers}} 个客户 · 筛选后合计 {{data.currency}} {{revenueAmount(data.filtered_amount,data.filtered_amount_scope||filteredClientId)}}</span></div>
              <CollapsibleHint><p class="revenue-help">排名按本期金额降序，同额按客户名称及编号排列；区间筛选后保留原排名。仅列出所选统计周期和所属日期范围内有项目的客户；全年或历史全部请切换统计周期。上方总营收和趋势不受排名、金额、客户关键词筛选影响。</p></CollapsibleHint>
              <StatisticsTable v-if="data.ranking_included" :rows="data.distribution_rows||data.items" :columns="rankingColumns" @filtered="rankingFiltered=$event"><template #cell="{row,column,value}">
                <span v-if="column.key==='amount'"><RevenueOrderDetails :row="row" :query="orderDetailQuery" :period-label="data.period.label"/><RevenuePendingOrderDetails :row="row"/></span>
                <StatisticsOrderDetails v-else-if="column.key==='order_count'" :orders="row.orders||[]" :label="value" :show-money="false"/>
                <el-button v-else-if="column.key==='operation'" link type="primary" @click="trackClient(row.key)">跟踪</el-button><span v-else>{{value}}</span>
              </template></StatisticsTable>
              <details class="revenue-distribution" :open="sections.customerCharts" @toggle="toggleSection('customerCharts',$event)"><summary @click.prevent="setSection('customerCharts',!sections.customerCharts)">新老客户与订单数量分布（饼图）</summary><StatisticsCustomerCharts :module="orderDetailQuery.project_type" v-if="sections.customerCharts&&data.customer_charts_included" :rows="rankingFiltered" chart-group="customers"/></details>
            </el-tab-pane>
            <el-tab-pane label="周期趋势／客户跟踪" name="trend" lazy>
              <AppForm data-auto-draft="off" :model="filters" inline><el-form-item label="跟踪客户"><el-select v-model="focusClient" filterable clearable placeholder="全部客户汇总" style="width:320px;max-width:100%" @change="load"><el-option v-for="item in data.client_options" :key="item.key" :label="item.name" :value="item.key" /></el-select></el-form-item></AppForm>
              <CollapsibleHint><p class="revenue-help">{{focusName}} · {{displayedPeriod==='all'?'历史全部':'最近12个'+periodLabel}} · {{data.currency}}。鼠标移到柱形可查看金额；下表列出每期同比、环比。</p></CollapsibleHint>
              <svg class="revenue-chart" viewBox="0 0 1000 210" role="img" :aria-label="`${focusName}营收趋势`"><line x1="30" :y1="chart.zero" x2="990" :y2="chart.zero" stroke="currentColor" opacity=".25" /><g v-for="(item,index) in chart.bars" :key="item.start"><title>{{item.label}}：{{data.currency}} {{revenueAmount(item.amount,item,trendClientId)}}</title><rect :x="42+index*79" :y="item.y" width="42" :height="Math.max(item.height,1)" rx="3" :fill="Number(item.amount)>=0?'#415a77':'#b45309'" /><text :x="63+index*79" y="199" text-anchor="middle" font-size="11">{{item.label.replace('年','/').replace('第','').replace('季度','季')}}</text></g></svg>
              <el-table :data="data.timeline" border max-height="400"><el-table-column prop="label" label="周期" min-width="130" /><el-table-column label="日期范围" min-width="200"><template #default="{row}">{{row.start}} 至 {{row.end}}</template></el-table-column><el-table-column label="营收金额" min-width="130" align="right"><template #default="{row}">{{revenueAmount(row.amount,row,trendClientId)}}<el-tag v-if="row.missing" size="small" type="warning">待补</el-tag></template></el-table-column><el-table-column label="同比" min-width="110"><template #default="{row}">{{revenueChange(row.yoy)}}</template></el-table-column><el-table-column label="环比" min-width="110"><template #default="{row}">{{revenueChange(row.mom)}}</template></el-table-column></el-table>
            </el-tab-pane>
          </el-tabs></details>
          <details class="revenue-tax-region" :open="sections.tax" @toggle="toggleSection('tax',$event)"><summary @click.prevent="setSection('tax',!sections.tax)">含税/不含税</summary><template v-if="sections.tax"><p class="revenue-help">沿用当前项目类型、日期、币种、客户及排名区间；税价分别汇总，特殊结算按实际结算金额计入营收，其他项目按项目计费金额计入。</p><StatisticsTaxOverview :module="orderDetailQuery.project_type" :client-id="clientId" v-if="data.tax_included" :revenue-currency="data.currency" :key="taxChartKey" :periods="[{orders:data.tax_orders||[]}]" :summaries="data.tax_summaries||{}"/>
           <details class="revenue-distribution" :open="sections.amountCharts" @toggle="toggleSection('amountCharts',$event)"><summary @click.prevent="setSection('amountCharts',!sections.amountCharts)">含税与不含税项目金额分布（饼图）</summary><StatisticsCustomerCharts :module="orderDetailQuery.project_type" v-if="sections.amountCharts&&data.amount_charts_included" :rows="data.distribution_rows||[]" chart-group="amounts"/></details>
          </template></details>
          </template>
        </template>
      </div>
    </div>
    <template #footer><span class="revenue-help">{{data?.generated_at?`统计时间：${formatBusinessDateTime(data.generated_at)}`:''}}</span><el-button @click="$emit('update:modelValue',false)">关闭</el-button></template>
  </DraggableFormDialog>
</template>

<script setup>
import {fullDepositRefundOption} from '@/utils/paymentConfirmation'
import {usePrimaryManagerRefresh} from '@/composables/usePrimaryManagerRefresh'

import { useFilterSession } from '@/composables/useFilterSession'

import StatisticsExchangeRates from './StatisticsExchangeRates.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,onBeforeUnmount,onMounted,reactive,ref,watch} from 'vue'
import {getTranslationRevenue} from '@/api/translationRevenue'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {revenuePeriods,rankShortcuts,revenueChange,normalizedRange} from '@/utils/revenueStatistics'
import {statisticsAmountScope,statisticsMoneyText} from '@/utils/statisticsMoney'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import StatisticsTable from './StatisticsTable.vue'
import StatisticsOrderDetails from './StatisticsOrderDetails.vue'
import StatisticsCustomerCharts from './StatisticsCustomerCharts.vue'
import StatisticsTaxOverview from './StatisticsTaxOverview.vue'
import AppForm from './AppForm.vue'
import FinanceManagerFilterButton from './FinanceManagerFilterButton.vue'
import RevenueOrderDetails from './RevenueOrderDetails.vue'
import RevenuePendingOrderDetails from './RevenuePendingOrderDetails.vue'

const props=defineProps({modelValue:Boolean,clientId:[String,Number]})
defineEmits(['update:modelValue'])
const body=ref(),{fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const projectTypes = [{value:'all',label:'全部项目'},{value:'translation',label:'笔译'},{value:'interpretation',label:'口译'},{value:'annotation',label:'标注'},{value:'recruitment',label:'招聘'},{value:'development',label:'开发/AI项目'}]
const initial=()=>({projectType:'all',period:'month',anchor:businessDateTimeInputValue().slice(0,10),currency:'ALL',paymentStatus:'all',managers:{only_mine:false,manager_ids:[],manager_basis:'customer'},keyword:'',rankMin:null,rankMax:null,amountMin:null,amountMax:null})
const response=ref(null),activeCurrency=ref(''),taxChartRevision=ref(0)
const currencyReports=computed(()=>response.value?.currency_reports||[])
const data=computed(()=>activeCurrency.value==='SUMMARY'&&response.value?.summary_report?response.value.summary_report:currencyReports.value.length?(currencyReports.value.find(item=>item.currency===activeCurrency.value)||currencyReports.value[0]):response.value)
function changeCurrencyReport(){if(page.value!==1){page.value=1;void load()}else orderDetailQuery.value={...orderDetailQuery.value,currency:data.value?.report_key||data.value?.currency}}
const filters=reactive(initial()),error=ref(''),loading=ref(false),page=ref(1),activeTab=ref('ranking'),advancedVisible=ref(false),focusClient=ref('')
useFilterSession("components/common/RevenueStatisticsDialog.vue", { filters, page, activeTab })

const displayedPeriod = ref('month')
const rankingFiltered=ref([])
const sections=reactive({ranking:false,tax:false,customerCharts:false,amountCharts:false})
function toggleSection(name,event){if(event.target===event.currentTarget)setSection(name,event.currentTarget.open)}
function setSection(name,opened){if(sections[name]===opened)return;sections[name]=opened;if(opened){const flags={ranking:'ranking_included',tax:'tax_included',customerCharts:'customer_charts_included',amountCharts:'amount_charts_included'};if(!data.value?.[flags[name]])void load()}}
const taxChartKey=computed(()=>`${taxChartRevision.value}:${data.value?.report_key||data.value?.currency||''}`)
const rankingColumns=[{key:'rank',label:'排名',width:90},{key:'client_name',label:'客户名称',width:180},{key:'amount',label:'本期营收',width:160,format:row=>revenueAmount(row.amount,row),sort:row=>Number(row.amount)},{key:'projects',label:'计费项目数',width:130},{key:'order_count',label:'订单数（全部项目）',width:160},{key:'cohort',label:'新老客户',format:row=>({new:'新客户',old:'老客户',unknown:'未关联客户'}[row.cohort]||'未关联客户')},{key:'yoy',label:'同比',format:row=>revenueChange(row.yoy),sort:row=>Number(row.yoy?.rate??-Infinity)},{key:'mom',label:'环比',format:row=>revenueChange(row.mom),sort:row=>Number(row.mom?.rate??-Infinity)},{key:'operation',label:'操作',filter:false,sortable:false}]

const orderDetailQuery = ref({})
const trendClientId=computed(()=>data.value?.client_options?.find(item=>item.key===data.value?.focus_client)?.id||props.clientId)
const filteredClientId=computed(()=>props.clientId||(data.value?.total===1?data.value.items?.[0]?.client_id:null))
function revenueDifference(baseline){
  const sources=[data.value.overall,baseline].filter(row=>row.amount_modules?.length)
  return revenueAmount(baseline.difference,statisticsAmountScope(sources,orderDetailQuery.value.project_type,props.clientId))
}
function revenueAmount(value,scope,clientId=props.clientId){
  const source=clientId&&typeof scope==='object'&&!scope?.client_id?{...scope,client_id:clientId}:scope
  return statisticsMoneyText(value,source||clientId,orderDetailQuery.value.project_type)
}
let timer, controller, pendingKey, sequence = 0
const currencies=computed(()=>[...new Set([filters.currency,...(response.value?.currencies||['CNY'])])].filter(code=>code!=='ALL'))
const advancedCount=computed(()=>[filters.rankMin,filters.rankMax,filters.amountMin,filters.amountMax].filter(v=>v!=null&&v!=='').length)
const rankRange=computed(()=>normalizedRange(filters.rankMin,filters.rankMax))
const amountRange=computed(()=>normalizedRange(filters.amountMin,filters.amountMax))
const amountShortcuts=computed(()=>data.value?.amount_shortcuts ?? [])
const percentFormatter = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 2 })
const activeRankShortcut=computed(()=>activeShortcut(rankShortcuts,rankRange.value,amountRange.value))
const activeAmountShortcut=computed(()=>activeShortcut(amountShortcuts.value,amountRange.value,rankRange.value))
const periodLabel=computed(()=>revenuePeriods.find(item=>item.value===displayedPeriod.value)?.label||'月')
const focusName=computed(()=>data.value?.client_options?.find(item=>item.key===data.value?.focus_client)?.name||'全部客户')
const rangeLabel=computed(()=>{const [r1,r2]=normalizedRange(filters.rankMin,filters.rankMax),[a1,a2]=normalizedRange(filters.amountMin,filters.amountMax);return [r1!=null||r2!=null?`排名 ${r1??1}–${r2??'不限'}名`:'',a1!=null||a2!=null?`${filters.currency} ${a1??'不限'}–${a2??'不限'}`:''].filter(Boolean).join('；')})
const chart=computed(()=>{const items=data.value?.timeline||[],values=items.map(item=>Number(item.amount)),max=Math.max(0,...values),min=Math.min(0,...values),span=max-min||1,zero=170*max/span+8;return {zero,bars:items.map(item=>{const amount=Number(item.amount);return {...item,y:amount>=0?zero-170*amount/span:zero,height:170*Math.abs(amount)/span}})}})
function params(){const [rankMin,rankMax]=normalizedRange(filters.rankMin,filters.rankMax),[amountMin,amountMax]=normalizedRange(filters.amountMin,filters.amountMax);return {include_ranking:sections.ranking,include_tax:sections.tax,include_customer_charts:sections.ranking&&sections.customerCharts,include_amount_charts:sections.tax&&sections.amountCharts,include_trend:sections.ranking&&activeTab.value==='trend',project_type:filters.projectType,payment_status:filters.paymentStatus,period:filters.period,anchor:filters.anchor,currency:filters.currency,keyword:filters.keyword.trim()||undefined,rank_min:rankMin,rank_max:rankMax,amount_min:amountMin,amount_max:amountMax,client_basis:'{}',focus_client:focusClient.value||undefined,skip:(page.value-1)*20,limit:20,...filters.managers,client_id:props.clientId}}
async function load() {
  clearTimeout(timer)
  const query = params()
  const key = JSON.stringify(query)
  if (pendingKey === key) return
  const current = ++sequence
  controller?.abort()
  controller = new AbortController()
  pendingKey = key
  loading.value = true
  error.value = ''
  try {
    const result = await getTranslationRevenue(query, { signal: controller.signal })
    if (current !== sequence) return
    const selected=activeCurrency.value==='SUMMARY'&&result.summary_report?result.summary_report:result.currency_reports?.find(item=>item.currency===activeCurrency.value)||result.currency_reports?.[0]||result
    activeCurrency.value=selected.report_key||selected.currency
    const lastPage = Math.max(1, Math.ceil(selected.total / query.limit))
    if (page.value > lastPage) {
      page.value = lastPage
      return load()
    }
    displayedPeriod.value = query.period
    const { project_type, period, anchor, currency, manager_ids, only_mine, manager_basis, excluded_customers, client_id, payment_status } = query
    const detailQuery = { project_type, period, anchor, currency:selected.report_key||selected.currency, manager_ids, only_mine, manager_basis, excluded_customers, client_id, payment_status }
    if (JSON.stringify(orderDetailQuery.value) !== JSON.stringify(detailQuery)) {
      orderDetailQuery.value = detailQuery
    }
    response.value = result
    taxChartRevision.value++
  } catch (e) {
    if (current === sequence && e.code !== 'ERR_CANCELED') {
      error.value = getLocalizedErrorMessage(e, '营收统计加载失败')
    }
  } finally {
    if (current === sequence) {
      pendingKey = undefined
      loading.value = false
    }
  }
}
function changeRevenueTab(value){if(value==='trend'&&props.modelValue&&!data.value?.trend_included)void load()}
function changePage(value) {
  if (loading.value || value === page.value) return
  page.value = value
  void load()
}
function search(){page.value=1;void load()}
function changeProjectType(){focusClient.value='';search()}
function changeManagers(){
  focusClient.value=''
  search()
}
function queueSearch(value){clearTimeout(timer);controller?.abort();sequence++;pendingKey=undefined;loading.value=false;if(!value.trim())search();else timer=setTimeout(search,400)}
function activeShortcut(items,[min,max],otherRange){
  if (otherRange.some(value=>value!=null)) return
  return items.find(item=>item.min===min&&(item.max??undefined)===max)
}
function amountShare(customers) {
  const total = data.value?.amount_shortcut_total
  return percentFormatter.format(total ? customers / total : 0)
}
function chooseShortcut(kind,item){
  if (kind==='rank') {
    Object.assign(filters,{rankMin:item.min,rankMax:item.max,amountMin:null,amountMax:null})
  } else {
    Object.assign(filters,{rankMin:null,rankMax:null,amountMin:item.min,amountMax:item.max})
    activeTab.value='ranking'
  }
  search()
}
function clearRank(){filters.rankMin=null;filters.rankMax=null;search()}
function clearAmount(){filters.amountMin=null;filters.amountMax=null;search()}
function clearRanges(){filters.rankMin=null;filters.rankMax=null;filters.amountMin=null;filters.amountMax=null;search()}
function restoreFilterDefaults(){Object.assign(filters,initial());focusClient.value='';activeTab.value='ranking'}
function reset(){restoreFilterDefaults();if(props.modelValue)search()}

function trackClient(key){focusClient.value=key;activeTab.value='trend';void load()}
watch(()=>props.modelValue,visible=>{sequence++;controller?.abort();clearTimeout(timer);pendingKey=undefined;clearFieldSearch();advancedVisible.value=false;Object.keys(sections).forEach(key=>sections[key]=false);response.value=null;if(visible)load();else loading.value=false},{immediate:true})
onMounted(()=>window.addEventListener('currency-rates-changed',refreshRates))
function refreshRates(){if(props.modelValue)void load()}
onBeforeUnmount(()=>{window.removeEventListener('currency-rates-changed',refreshRates);sequence++;controller?.abort();clearTimeout(timer)})
usePrimaryManagerRefresh(search,()=>props.modelValue)
</script>

<style scoped>
:global(.revenue-missing-popover){max-width:calc(100vw - 32px)}
.revenue-shortcut-section>summary{width:fit-content;cursor:pointer;font-size:13px;color:var(--el-text-color-regular)}
.revenue-ranking-region,.revenue-tax-region{margin-top:18px;border:1px solid var(--el-border-color-light);border-radius:8px;padding:12px}.revenue-ranking-region>summary,.revenue-tax-region>summary{cursor:pointer;font-weight:600;padding:6px 0}.revenue-distribution{margin-top:16px}.revenue-distribution>summary{cursor:pointer;font-size:14px;color:var(--el-text-color-regular)}.revenue-tax-data{margin-top:20px}.revenue-tax-data>h3{font-size:16px;margin-bottom:8px}
.revenue-shortcuts .el-button[aria-pressed="true"]{background:#000;border-color:#000;color:#fff}
.revenue-shortcuts .revenue-amount-shortcut { height: auto; padding: 8px 12px; }
.revenue-amount-shortcut-content { display: grid; gap: 4px; line-height: 1.3; text-align: left; }
.revenue-amount-shortcut-content > span { font-size: 12px; }
.revenue-project-comparison { margin: 12px 0; }
.revenue-project-comparison h3 { margin: 0 0 8px; font-size: 15px; }
:global(.el-dialog.revenue-statistics-dialog) { height: 90vh; box-sizing: border-box; }
:global(.revenue-statistics-dialog > .el-dialog__body) { scrollbar-gutter: stable; overflow-anchor: none; }
.revenue-initial-loading { padding: 16px 0; color: var(--el-text-color-secondary); }
:global(.revenue-statistics-dialog){display:flex;flex-direction:column;max-height:90vh;overflow:hidden}:global(.revenue-statistics-dialog>.el-dialog__header),:global(.revenue-statistics-dialog>.el-dialog__footer){flex:none}:global(.revenue-statistics-dialog>.el-dialog__body){flex:1;min-height:0;overflow-y:auto}:global(.revenue-statistics-dialog>.el-dialog__footer){border-top:1px solid var(--el-border-color-light);background:#f8fafc;display:flex;align-items:center;justify-content:space-between;gap:12px}.revenue-query{display:flex;flex-wrap:wrap;gap:10px}.revenue-query :deep(.el-form-item){margin-right:0;margin-bottom:8px}.revenue-help{font-size:12px;color:var(--el-text-color-secondary);line-height:1.7}.revenue-shortcuts{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}.revenue-shortcuts .el-button+.el-button{margin-left:0}.revenue-shortcuts>span{font-size:12px}.revenue-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:12px 0}.revenue-cards>div{padding:16px;border:1px solid var(--el-border-color-light);border-radius:8px;display:flex;flex-direction:column;gap:8px}.revenue-cards strong{font-size:24px;color:var(--el-text-color-primary)}.revenue-cards small,.revenue-cards span{font-size:12px;color:var(--el-text-color-secondary)}.revenue-period{margin:14px 0 0}.revenue-ranking-toolbar{display:flex;gap:16px;align-items:center;flex-wrap:wrap}.revenue-ranking-toolbar>span{font-size:13px}.el-pagination{margin-top:12px}.revenue-range-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.revenue-range{display:flex;gap:8px;align-items:center;max-width:100%}.revenue-range .el-input-number{width:140px;max-width:42%}.revenue-chart{width:100%;height:auto;max-height:250px;color:var(--el-text-color-secondary)}@media(max-width:700px){.revenue-cards{grid-template-columns:1fr}.revenue-range-grid{grid-template-columns:1fr}.revenue-cards strong{font-size:20px}}
</style>

<style>
@media (max-width: 700px) {
  .revenue-statistics-dialog:not(.is-maximized):not(.is-fullscreen) {
    width: calc(100vw - 32px) !important;
    max-width: calc(100vw - 32px);
  }
}
</style>
