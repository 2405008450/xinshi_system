<template>
  <section v-loading="busy">
    <h3>未结清结算单元</h3>
    <el-alert v-if="error" :title="error" type="error"/>
    <el-button v-if="!loaded" type="primary" plain @click="load">查询未结清结算单元</el-button>
    <template v-else>
    <div class="tools">
      <el-input v-model="search" placeholder="客户、账期、订单、项目" clearable @keyup.enter="query"/>
      <el-select v-model="module" clearable placeholder="全部项目"><el-option v-for="(name,key) in modules" :key="key" :value="key" :label="name"/></el-select>
      <el-select v-model="currency" clearable placeholder="全部币种"><el-option v-for="code in currencies" :key="code" :label="code" :value="code"/></el-select>
      <el-select v-model="paid" clearable placeholder="付款状态"><el-option label="未付款" value="no"/><el-option label="部分付款" value="part"/></el-select>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="来单开始日期" end-placeholder="来单结束日期"/>
      <el-button @click="query();load()">查询</el-button><el-button @click="reset">重置</el-button>
    </div>
    <p>{{clients.length}} 个客户 · {{rows.length}} 个未结清单元 · 待收 {{total(rows)}}。缺少应收金额的单元标为待补。</p>
    <el-switch v-model="byClient" active-text="按客户汇总"/>
    <el-table :data="list.slice((page-1)*pageSize,page*pageSize)" max-height="480">
      <el-table-column label="客户" prop="clientName" min-width="155"/>
      <el-table-column v-if="byClient" label="未结清单元" prop="count"/>
      <template v-else>
        <el-table-column label="账期" prop="period"/>
        <el-table-column label="结算单元 / 对账单" min-width="220"><template #default="{row}">
          <el-button link type="primary" @click="emit('statement',row)">{{row.label}}</el-button>
          <IncomingMissingProjects :projects="row.missing_projects"/>
        </template></el-table-column>
        <el-table-column label="应收金额" prop="amountText"/><el-table-column label="实收金额" prop="receivedText"/>
      </template>
      <el-table-column label="待收金额" prop="remainingText"/>
    </el-table>
    <el-pagination v-model:current-page="page" :page-sizes="[10,20,50]" v-model:page-size="pageSize" @size-change="page=1" :total="list.length" layout="sizes,total,prev,pager,next"/>
    </template>
  </section>
</template>
<script setup>
import {formatFinanceAmount,financeClientId,financeSummaryModule} from '@/utils/financeAmountDisplay'
import {formatFinanceGap} from '@/utils/financeGap'
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import api from '@/api'
import {matchesSearchFields} from '@/utils/searchMatching'
import IncomingMissingProjects from './IncomingMissingProjects.vue'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({revision:Number}),emit=defineEmits(['statement'])
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
const currency=ref(''),data=ref([]),page=ref(1),pageSize=ref(20),byClient=ref(false),search=ref(''),keyword=ref(''),module=ref(''),paid=ref(''),dates=ref(null),busy=ref(false),error=ref('')
const loaded=ref(false)
let controller,timer
async function load(){
 controller?.abort()
 const current=controller=new AbortController()
 busy.value=true;error.value=''
 try{
   const result=await api.get('/finance-payment-screenshots/reconciliation/outstanding',{signal:current.signal,timeout:120000})
   if(controller===current){data.value=result;loaded.value=true}
 }catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'未结清单元加载失败')}
 finally{if(controller===current)busy.value=false}
}
watch(()=>props.revision,()=>{
 controller?.abort()
 loaded.value=false
 data.value=[]
 error.value=''
})
onBeforeUnmount(()=>{controller?.abort();clearTimeout(timer)})
function query(){clearTimeout(timer);keyword.value=search.value;page.value=1}
watch(search,v=>{clearTimeout(timer);if(v)timer=setTimeout(query,400);else query()})
function reset(){dates.value=null;currency.value=module.value=paid.value=search.value='';query()}
const currencies=computed(()=>[...new Set(data.value.flatMap(r=>r.balances?.map(b=>b.currency)||[]).filter(Boolean))])
function totals(items,key){
 const sums=new Map()
 let missing=false
 for(const r of items)for(const b of r.balances||[{currency:'CNY',...r}]){
   if(currency.value&&currency.value!==b.currency)continue
   if(b[key]==null){missing=true;continue}
   sums.set(b.currency,(sums.get(b.currency)||0)+Math.round(Number(b[key])*100))
 }
 const clientId=financeClientId(items)
 const type=financeSummaryModule(items)
 const result=[...sums].map(([code,value])=>code+' '+(key==='remaining'
   ?formatFinanceGap((value/100).toFixed(2),type,clientId,'total','实际待收')
   :formatFinanceAmount(value/100,type,2,'-','total',clientId)))
 if(missing)result.push('待补')
 return result.join(' / ')||'—'
}
const rows=computed(()=>data.value.filter(r=>(!currency.value||r.balances?.some(b=>b.currency===currency.value))&&(!module.value||module.value===r.module)&&(!paid.value||(paid.value==='part')===r.paid)
 &&(!dates.value?.length||r.date>=dates.value[0]&&r.date<=dates.value[1])
 &&matchesSearchFields([r.clientName,r.label,r.period,r.projectName,r.amount,r.remaining,...(r.balances||[]).flatMap(b=>Object.values(b))],keyword.value)).map(r=>({...r,amountText:totals([r],'amount'),receivedText:totals([r],'received'),remainingText:total([r])})))
const total=items=>totals(items,'remaining')
const clients=computed(()=>{
 const grouped=new Map()
 for(const r of rows.value){
   if(!grouped.has(r.client))grouped.set(r.client,[])
   grouped.get(r.client).push(r)
 }
 return Array.from(grouped.values(),items=>({clientName:items[0].clientName,count:items.length,remainingText:total(items)})).sort((a,b)=>b.count-a.count)
})
const list=computed(()=>byClient.value?clients.value:rows.value)
watch(list,()=>page.value=1)
</script>
<style scoped>
.tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.tools>.el-input,.tools>.el-select{width:190px}
</style>
