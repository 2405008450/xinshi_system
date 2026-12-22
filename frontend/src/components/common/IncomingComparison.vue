<template>
  <div ref="panel" class="comparison">
    <div class="comparison-heading">
      <strong>{{data.currency}} {{data.report.amount}} · {{data.saved?'核对时的明细':'按当前台账查询，可能与历史数量不同'}}</strong>
      <IncomingOriginal v-if="row?.image" :row="row" @viewing="$emit('viewing',$event)"/>
    </div>
    <p v-if="data.restricted">上方统计覆盖全部客户，下方明细仅列本次分派客户有权查看的项目。</p>
    <nav>
      <button v-for="key in tabs" :key="key" type="button" :aria-pressed="active===key" @click="active=key">
        {{titles[key]}} {{groups[key].length}}
      </button>
    </nav>
    <details v-if="active==='payments'||active==='net'" :key="active" class="explanation">
      <summary>{{titles[active]}}与同额单元有什么区别？</summary>
      <p>同额单元按未结清的结算单元计数。应收、待收、项目计费或付款计划等任一金额与进账同币种、同金额，就计入一次。</p>
      <template v-if="active==='payments'">
        <p>同额付款登记按已人工登记的实付记录计数。实付币种和金额与进账一致就列出，已结清的项目也可能出现。还需核实客户、账户和付款日期。</p>
        <p>例如，进账 300 元，某项目应收 600 元，已登记实付 300 元，还待收 300 元。两边都会列出这笔业务，数量不能直接相加。</p>
      </template>
      <p v-else>实际待收同额只保留其中剩余待收金额与进账相同的单元。例如，合并单中一张订单计费 300 元，整组仍待收 800 元，进账 300 元时只计入同额单元。</p>
    </details>
    <p v-else>同额按应收、待收、项目计费、付款计划等依据统计。同一单元只计一次。交叉匹配要求同一个结算单元同时符合所选条件。</p>
    <div v-if="active==='projects'">候选客户名 {{Object.values(data.names).join('、')||'无'}} · 含已结清项目</div>
    <div v-if="!groups[active].length" class="empty">{{data.restricted?'当前权限范围内没有相应明细':'没有符合条件的记录'}}</div>
    <article v-for="(item,index) in entries" :key="active+'-'+(offset+index)">
      <details v-if="item.grouped" class="orders">
        <summary><b>{{offset+index+1}}. {{item.clientName}} · {{item.heading}}</b></summary>
        <div v-if="item.projectName">项目名称 {{item.projectName}}</div>
        <div v-if="item.numbers.length">订单 {{item.numbers.join('、')}}</div>
      </details>
      <template v-else>
        <b>{{offset+index+1}}. {{item.clientName}} · {{item.heading}}</b>
        <div v-if="item.projectName&&!item.heading.includes(item.projectName)">{{item.projectName}}</div>
      </template>
      <div v-if="item.names.length" class="ok">候选客户名 {{item.names.join('、')}}</div>
      <div>账期 {{item.period||'—'}} · 来单 {{item.date||'—'}} · 建单 {{item.created?formatBusinessDateTime(item.created):'—'}}</div>
      <template v-if="item.date_status">
        <div>{{item.method||'未填收款账户'}} · {{item.stage_label}} · {{data.currency}} {{item.amount}}</div>
        <div>登记日期 {{item.start_date||'—'}}{{item.end_date&&item.start_date!==item.end_date?' 至 '+item.end_date:''}} · {{titles[item.date_status]}}</div>
      </template>
      <template v-else-if="item.balances">
        <div v-for="balance in item.balances" :key="balance.currency">
          {{balance.currency}} · 应收 {{balance.amount??'—'}} · 已收 {{balance.received??'—'}} · 待收 {{balance.remaining??'—'}}
          {{item.full||Number(balance.remaining)===0&&balance.remaining!=null?'（已结清）':''}}
        </div>
      </template>
      <template v-else>
        <div>比对依据 {{item.basis}} · {{data.currency}} {{item.reference}} · 相差 {{item.gap}}</div>
        <div :class="item.net_exact?'ok':'warn'">实际待收 {{data.currency}} {{item.remaining}} · {{item.net_exact?'待收同额':'待收不同额'}}</div>
        <div v-if="data.report.dates">截止 {{data.report.dates.cutoff}} · {{item.eligible==null?'日期待核实':item.eligible?'来单及建单日期符合':'来单或建单日期过晚'}}</div>
      </template>
      <div v-if="onCandidate" class="match-action">
        <el-button type="primary" size="small" @click.stop="onCandidate(item)">匹配</el-button>
      </div>
    </article>
    <el-pagination v-if="total" v-model:current-page="page" v-model:page-size="pageSize"
      :total="total" :page-sizes="[10,20,50]" :pager-count="5" :teleported="false"
      size="small" layout="total, sizes, prev, pager, next" @size-change="page=1"/>
  </div>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import IncomingOriginal from './IncomingOriginal.vue'
defineEmits(['viewing'])
const props=defineProps({data:{type:Object,required:true},row:Object,kind:{type:String,required:true},onCandidate:Function})
const active=ref(props.kind)
watch(()=>props.kind,v=>active.value=v)
const titles={exact:'同额单元',net:'实际待收同额',payments:'同额付款登记',near:'近似金额',projects:'客户名候选项目',
  combined:'客户名＋金额',combined_date:'客户名＋金额＋日期',eligible:'金额＋项目日期符合',late:'项目日期过晚',missing_unit:'项目日期待核实',
  payment_dates:'同日或区间内',same_day:'同日',in_range:'付款区间内',within_five:'相差 1 至 5 天',overdue:'相差超过 5 天',
  outside_range:'付款区间外',missing:'登记日期待核实',unknown:'交易日期待核实'}
const groups=computed(()=>{
  const {exact,payments,near,projects}=props.data
  const combined=exact.filter(i=>i.names.length)
  const result={exact,payments,near,projects,combined,combined_date:combined.filter(i=>i.eligible),
    net:exact.filter(i=>i.net_exact),eligible:exact.filter(i=>i.eligible),late:exact.filter(i=>i.eligible===false),
    missing_unit:exact.filter(i=>i.eligible==null),payment_dates:payments.filter(i=>['same_day','in_range'].includes(i.date_status))}
  for(const key of ['within_five','overdue','outside_range','missing'])result[key]=payments.filter(i=>i.date_status===key)
  return result
})
const tabs=computed(()=>[...new Set([
  ...(props.data.report.dates?['combined_date','combined','eligible']:['combined']),
  'exact','net','payments','near','projects',props.kind])])
const page=ref(1)
const panel=ref(null)
const pageSize=ref(10)
watch([page,pageSize,active],()=>{if(panel.value)panel.value.scrollTop=0},{flush:'post'})
const total=computed(()=>groups.value[active.value].length)
const offset=computed(()=>(page.value-1)*pageSize.value)
watch([active,()=>props.data],()=>page.value=1)
const entries=computed(()=>groups.value[active.value].slice(offset.value,offset.value+pageSize.value).map(item=>{
  // 历史明细的标题由项目类型、结算名称和代表订单号拼成。
  const label=item.label||''
  const number=item.orderNo
  const suffix=' · '+number
  const title=number&&label.endsWith(suffix)?label.slice(0,-suffix.length):label
  const numbers=[...new Set([...(item.orders||[]),number].filter(Boolean))]
  const grouped=/(^| · )多单合并\s/.test(title)||numbers.length>1
  let heading=title||label||number||'—'
  if(!grouped&&number&&!/ · (对账单|特殊结算)/.test(title)){
    const type=title.split(' · ')[0]
    heading=title.includes(' · ')?type+suffix:number
  }
  return {...item,heading,grouped,numbers}
}))
</script>
<style scoped>
.comparison{max-height:min(560px,65vh);overflow:auto;overflow-wrap:anywhere;line-height:1.6}
.comparison-heading{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
summary{cursor:pointer;color:var(--el-color-primary)}
.orders[open],.explanation{margin-bottom:8px}
.orders[open] div{padding-left:1.2em}
.explanation p{margin:6px 0}
.match-action{text-align:right}
.el-pagination{position:sticky;bottom:0;flex-wrap:wrap;gap:4px;background:var(--el-bg-color);padding:8px 0}
button{cursor:pointer;border:1px solid var(--el-border-color);background:white;color:inherit;padding:5px 8px;border-radius:4px}
button[aria-pressed=true]{background:var(--el-color-primary);color:white}
article,.empty{padding:10px 0;border-top:1px solid var(--el-border-color-lighter)}
.ok{color:var(--el-color-success)}.warn{color:var(--el-color-warning)}
</style>
