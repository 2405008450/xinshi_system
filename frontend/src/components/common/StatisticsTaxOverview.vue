<template>
  <div class="statistics-tax-overview">
    <p>含税、不含税分别统计；缺少一种税价不会用另一种代替，也不把两种金额相加。点击饼图或图例查看对应订单。</p>
    <div class="tax-panels">
      <section v-for="basis in bases" :key="basis" class="tax-panel" :data-tax-basis="basis">
        <h3>{{statisticsTaxLabel(basis)}}数据</h3>
        <StatisticsTable :rows="amountRows[basis]" :columns="amountColumns" :page-size="10"/>
        <p>共 {{orders.length}} 个母订单 · 金额完整 {{groups[basis].complete.length}} 单 · 部分待补 {{groups[basis].partial.length}} 单 · 金额未登记 {{groups[basis].missing.length}} 单</p>
        <details class="statistics-tax-pie" @toggle="event=>{if(event.target===event.currentTarget)pieOpen[basis]=event.currentTarget.open}"><summary>{{statisticsTaxLabel(basis)}}金额填写情况饼图（展开查看）</summary><ProjectStatusPie v-if="pieOpen[basis]" :title="statisticsTaxLabel(basis)+'金额填写情况'" unit="个母订单" :columns="states" :counts="counts(basis)" @select="slice=>open(basis,slice)"/></details>
        <el-button link type="primary" @click="open(basis)">查看全部{{statisticsTaxLabel(basis)}}订单</el-button>
      </section>
    </div>
    <DraggableFormDialog v-model="detailsVisible" :title="detailsTitle" width="min(1120px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close>
      <p>共 {{detailOrders.length}} 个母订单，沿用当前统计日期和客户筛选。</p>
      <StatisticsTable :rows="detailOrders" :columns="detailColumns" :height="440"/>
      <template #footer><el-button @click="detailsVisible=false">关闭</el-button></template>
    </DraggableFormDialog>
  </div>
</template>
<script setup>
import {computed,reactive,ref,watch} from 'vue'
import StatisticsTable from './StatisticsTable.vue'
import ProjectStatusPie from './ProjectStatusPie.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import {statisticsTaxLabel,statisticsOrderAmounts} from '@/utils/statisticsMoney'
import {convertedStatisticsMoney} from '@/utils/statisticsCurrencyConversion'
const props=defineProps({periods:{type:Array,default:()=>[]},summaries:{type:Object,default:()=>({})},selectedCurrency:String,exchangeRates:Object})
const amountRows=computed(()=>Object.fromEntries(['incl_tax','excl_tax'].map(basis=>[basis,props.selectedCurrency?[{...convertedStatisticsMoney(props.summaries[basis]||{},basis,props.selectedCurrency,props.exchangeRates),complete_order_count:props.summaries[basis]?.['converted_'+basis]?.complete_order_count||0}]:props.summaries[basis]?.amounts||[]])))
const bases=['incl_tax','excl_tax'],states=[{key:'complete',label:'金额完整'},{key:'partial',label:'部分待补'},{key:'missing',label:'金额未登记'}]
const orders=computed(()=>props.periods.flatMap(period=>period.orders||[]))
const state=(row,basis)=>!Object.keys(statisticsOrderAmounts(row,basis)).length?'missing':row['amount_complete_'+basis]?'complete':'partial'
const groups=computed(()=>Object.fromEntries(bases.map(basis=>[basis,Object.fromEntries(states.map(item=>[item.key,orders.value.filter(row=>state(row,basis)===item.key)]))])))
const counts=basis=>Object.fromEntries(states.map(item=>[item.key,{count:groups.value[basis][item.key].length}]))
const money=value=>value==null?'—':Number(value).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
const amountColumns=[{key:'currency',label:'币种'},{key:'total_amount',label:'项目金额',format:row=>money(row.total_amount)},{key:'average_amount',label:'单均金额（完整订单）',width:210,format:row=>money(row.average_amount)},{key:'complete_order_count',label:'完整计价订单数',width:170}]
const pieOpen=reactive({incl_tax:false,excl_tax:false})
const detailsVisible=ref(false),detailBasis=ref('incl_tax'),detailOrders=ref([]),detailsTitle=ref('')
const detailColumns=computed(()=>[{key:'client_short_name',label:'客户简称',width:180},{key:'order_no',label:'订单号',width:170},{key:'project_name',label:'项目名称',width:240},{key:'order_date',label:'订单日期',width:130},{key:'amounts_'+detailBasis.value,label:statisticsTaxLabel(detailBasis.value)+'项目金额',width:200,format:row=>Object.entries(statisticsOrderAmounts(row,detailBasis.value)).map(([code,value])=>code+' '+money(value)).join('；')||'金额未登记'},{key:'complete',label:'填写情况',width:140,format:row=>states.find(item=>item.key===state(row,detailBasis.value)).label}])
function open(basis,slice){detailBasis.value=basis;detailOrders.value=slice?groups.value[basis][slice.key]:orders.value;detailsTitle.value=statisticsTaxLabel(basis)+' · '+(slice?.label||'全部订单');detailsVisible.value=true}
watch(()=>props.periods,()=>detailsVisible.value=false)
</script>
<style scoped>
.statistics-tax-pie{margin:12px 0}.statistics-tax-pie>summary{cursor:pointer;margin-bottom:10px;color:var(--el-text-color-regular)}.statistics-tax-overview>p,.tax-panel>p{color:var(--el-text-color-secondary);font-size:13px;line-height:1.7}.tax-panels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.tax-panel{border:1px solid var(--el-border-color-light);border-radius:8px;padding:16px;min-width:0}.tax-panel h3{margin:0 0 14px}.tax-panel :deep(.statistics-pie){flex-direction:column}.tax-panel :deep(svg){width:220px}@media(max-width:900px){.tax-panels{grid-template-columns:1fr}}
</style>
