<template>
 <section v-loading="loading" class="finance-change-history">
  <CollapsibleHint><p>这里记录价格与付款资料的修改人、时间及修改前后内容，不是对账单历史版本。已有记录保持原样。</p></CollapsibleHint>
  <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
  <el-collapse v-model="expanded"><el-collapse-item v-for="event in items" :key="event.id" :name="event.id" :title="`${orderNo||''} · 第${event.revision}次 · ${event.actor_name||'—'} · ${formatBusinessDateTime(event.created_at)}`">
   <div class="finance-history-comparison"><section v-for="[title,data] in [['修改前',event.before||{}],['修改后',event.after||{}]]" :key="title"><h4>{{title}}</h4>
    <p v-if="data.settlement">结算模式：{{modes[data.settlement.payment_method]||'未设置'}} · 计价方式：{{data.aggregate_children===true?'子订单汇总':data.settlement.pricing_mode==='fixed'?'固定收费':module==='recruitment'?'人数':'工作量'}}</p>
    <pre>{{financeSummary(data,module,clientId)}}</pre>
    <template v-if="data.salary_pricing"><p v-for="(rate,index) in data.rates||[]" :key="index">{{rate.direction||'招聘服务费'}} · {{rate.project_subtype||'未关联项目子类型'}} · {{(rate.salary_period||data.salary_period)==='annual'?'年薪':'月薪'}} {{formatFinanceAmount(rate.salary_basis??data.salary_basis,module,null,'待填写','total',clientId)}} × {{rate.salary_multiplier??data.salary_multiplier??'待填写'}} 倍 · {{rate.quantity??'待填写'}} 人</p></template>
    <template v-if="data.settlement"><p>报价单：{{data.settlement.quotation_required?'需':'无需'}} · 对账单：{{data.settlement.statement_required?'需':'无需'}} · 发票：{{typeof data.settlement.invoice_requirement_override==='boolean'?(data.settlement.invoice_requirement_override?'需':'无需'):'按计费口径自动判断'}}</p><p v-for="[key,label] in [['quotation','报价单'],['statement','对账单'],['invoice','发票']]" :key="key">{{label}}说明：{{data.settlement.document_notes?.[key]||'—'}}</p><p>客户说明：{{data.settlement.customer_explanation||'—'}}</p></template>
   </section></div>
  </el-collapse-item></el-collapse>
  <el-empty v-if="!items.length&&!loading&&!error" description="暂无修改记录" :image-size="45"/>
  <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="total" layout="sizes,total,prev,pager,next" @current-change="load" @size-change="page=1;load()"/>
 </section>
</template>
<script setup>
import {onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import CollapsibleHint from './CollapsibleHint.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {financeSummary} from '@/utils/interpretationCustomerFinance'
import {translationSettlementModeLabels as modes} from '@/utils/settlementModes'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({clientId:[String,Number],module:{type:String,required:true},projectId:{type:String,required:true},orderNo:String,scope:{type:String,default:'project'}})
const items=ref([]),total=ref(0),page=ref(1),pageSize=ref(10),loading=ref(false),error=ref(''),expanded=ref([])
let controller,sequence=0
async function load(){controller?.abort();if(!props.projectId)return;const request=controller=new AbortController(),current=++sequence;loading.value=true;error.value='';expanded.value=[]
 try{const path=props.module==='interpretation'?`/interpretation-customer-finance/${props.scope}/${props.projectId}/history`:`/business-finance/${props.module}/project/${props.projectId}/history`;const result=await api.get(path,{params:{page:page.value,page_size:pageSize.value},signal:request.signal});if(current===sequence){items.value=result.items||[];total.value=result.total||0}}
 catch(cause){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(cause,'财务修改记录加载失败')}
 finally{if(current===sequence)loading.value=false}}
watch(()=>[props.module,props.scope,props.projectId],()=>{items.value=[];total.value=0;page.value=1;void load()},{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>.finance-history-comparison{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.finance-history-comparison>section{border:1px solid var(--el-border-color);border-radius:6px;padding:14px;min-width:0}.finance-history-comparison h4{margin:0 0 10px}.finance-history-comparison pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.finance-history-comparison p{overflow-wrap:anywhere}.el-pagination{margin-top:14px;flex-wrap:wrap}@media(max-width:640px){.finance-history-comparison{grid-template-columns:minmax(0,1fr)}}</style>
