<template>
  <section class="finance-process-query">
    <AppForm :model="filters" inline data-auto-draft="off" @submit.prevent="load">
      <el-form-item label="客户经理"><el-select v-model="filters.manager" style="width:185px" @change="load"><el-option label="沿用当前经理范围" value="scope"/><el-option label="本人" value="self"/><el-option label="全部客户经理" value="all"/><el-option label="指定客户经理" value="name"/></el-select><FinanceManagerNameSelect v-if="filters.manager==='name'" v-model="filters.person" @change="load"/></el-form-item>
      <el-form-item label="客户／项目"><el-input v-model="filters.keyword" clearable placeholder="客户、订单号或项目名称" @input="queue" @keyup.enter="apply"/></el-form-item>
      <el-form-item><el-button @click="load">查询</el-button><el-button @click="reset">重置</el-button><AdvancedFilterPopover :count="advancedCount" @clear="clearAdvanced"><el-form-item label="工作量"><el-select v-model="filters.workload" clearable placeholder="全部"><el-option label="已填写" value="filled"/><el-option label="未填写" value="missing"/></el-select></el-form-item><el-form-item label="单价"><el-select v-model="filters.price" clearable placeholder="全部"><el-option label="已填写" value="filled"/><el-option label="未填写" value="missing"/></el-select></el-form-item><el-form-item label="有效对账单"><el-select v-model="filters.statement" clearable placeholder="全部"><el-option label="需对账单且已有有效单" value="present"/><el-option label="需对账单但尚无有效单" value="missing"/><el-option label="无需对账单" value="not_required"/></el-select></el-form-item><el-form-item label="账单月份"><el-date-picker v-model="filters.months" type="months" value-format="YYYY-MM" clearable/></el-form-item></AdvancedFilterPopover></el-form-item>
    </AppForm>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <el-alert v-if="progressError" type="warning" :title="progressError" :closable="false"/>
    <p>匹配 {{matched.length}} 个项目。<el-button link @click="filters.workload='missing';apply()">未填工作量 {{processed.filter(row=>!row.completion.workload).length}} 项</el-button><el-button link @click="filters.price='missing';apply()">未填单价 {{processed.filter(row=>!row.completion.price).length}} 项</el-button></p>
    <el-table v-loading="loading" :data="matched.slice((page-1)*20,page*20)" border row-key="id">
      <el-table-column prop="order_no" label="订单号" min-width="165"/><el-table-column prop="project_name" label="项目名称" min-width="220"/><el-table-column prop="client_name" label="客户" min-width="180"/><el-table-column prop="manager_name" label="客户经理" min-width="120"/>
      <el-table-column label="工作量填写" width="125"><template #default="{row}"><el-button link :type="row.completion.workload?'primary':'warning'" @click="emit('price',row)">{{row.completion.workload?'已填写':'未填写'}}</el-button></template></el-table-column>
      <el-table-column label="单价填写" width="125"><template #default="{row}"><el-button link :type="row.completion.price?'primary':'warning'" @click="emit('price',row)">{{row.completion.price?'已填写':'未填写'}}</el-button></template></el-table-column>
      <el-table-column label="有效对账单" min-width="220"><template #default="{row}"><span v-if="!row.statement_required">无需对账单</span><span v-else-if="!row.statement_known">待核对</span><el-button v-else-if="!row.boards.length" link type="warning" @click="emit('statement',row)">尚无有效对账单 · 打开</el-button><el-button v-for="(board,index) in row.boards" :key="board.id||board.boardId||index" link type="primary" @click="emit('statement',{...row,statementBoardId:board.id||board.boardId})">{{board.number||board.boardName||board.name||'有效对账单 '+(index+1)}}</el-button></template></el-table-column>
      <el-table-column label="操作" width="150" fixed="right"><template #default="{row}"><el-button link @click="emit('price',row)">价格与付款</el-button></template></el-table-column>
    </el-table><el-pagination v-model:current-page="page" :total="matched.length" :page-size="20" layout="total,prev,pager,next"/>
  </section>
</template>
<script setup>
import {computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import api from '@/api'
import {getCustomerFinancePage} from '@/api/translationCustomerFinance'
import {financeProcessCompletion} from '@/utils/financeProcessStatus'
import {matchesSearchFields} from '@/utils/searchMatching'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import AppForm from './AppForm.vue'
import AdvancedFilterPopover from './AdvancedFilterPopover.vue'
import FinanceManagerNameSelect from './FinanceManagerNameSelect.vue'
const props=defineProps({module:{type:String,default:'translation'},query:{type:Object,default:()=>({})}})
const emit=defineEmits(['price','statement'])
const filters=reactive({manager:'scope',person:'',keyword:'',workload:'',price:'',statement:'',months:[]}),rows=ref([]),documents=ref([]),loading=ref(false),error=ref(''),progressError=ref(''),known=ref(false),page=ref(1),keyword=ref('')
const processed=computed(()=>rows.value.filter(row=>!row.billed_by_parent).map(row=>{const id=row.id;return {...row,order_no:row.order_no||row.orderNo,project_name:row.project_name||row.projectName,client_name:row.client_name||row.clientShortName||row.clientName,client_id:row.client_id||row.clientId,manager_name:row.client_manager_name||row.client_manager||row.clientManager||'未分配',billing_month:row.billing_month||row.billingMonth,completion:financeProcessCompletion(row,props.module),statement_required:props.module==='translation'?row.statementRequired===true:row.payload?.settlement?.statement_required!==false,statement_known:props.module==='translation'?Array.isArray(row.statementStatus):known.value,boards:props.module==='translation'?(row.statementStatus||[]):documents.value.filter(board=>board.status==='active'&&board.project_ids.includes(row.billing_root_id||id))}}))
const matched=computed(()=>processed.value.filter(row=>matchesSearchFields([row.order_no,row.project_name,row.client_name,row.manager_name],keyword.value)&&(!filters.months.length||filters.months.includes(row.billing_month))&&(!filters.workload||row.completion.workload===(filters.workload==='filled'))&&(!filters.price||row.completion.price===(filters.price==='filled'))&&(!filters.statement||(filters.statement==='not_required'?!row.statement_required:row.statement_required&&row.statement_known&&(row.boards.length>0)===(filters.statement==='present')))))
const advancedCount=computed(()=>['workload','price','statement'].filter(key=>filters[key]).length+Number(!!filters.months.length))
let controller,sequence=0,timer
function apply(){keyword.value=filters.keyword;page.value=1}
function queue(){clearTimeout(timer);if(!filters.keyword.trim())apply();else timer=setTimeout(apply,400)}
function clearAdvanced(){Object.assign(filters,{workload:'',price:'',statement:'',months:[]});apply()}
function reset(){Object.assign(filters,{manager:'scope',person:'',keyword:''});clearAdvanced();void load()}
watch(()=>[filters.workload,filters.price,filters.statement,JSON.stringify(filters.months)],()=>page.value=1)
async function load(){controller?.abort();const request=controller=new AbortController(),current=++sequence;loading.value=true;error.value='';progressError.value='';known.value=false;documents.value=[];try{const params={...props.query};if(filters.manager!=='scope'){delete params.manager_ids;delete params.fixed_manager_name;params.only_mine=filters.manager==='self';params.client_manager=filters.manager==='name'?filters.person:''}const values=[];let skip=0,total=0;do{const query={...params,skip,limit:100};const data=props.module==='translation'?await getCustomerFinancePage({...query,ledger_view:true,ledger_audit:true,paginate_children:true},{signal:request.signal}):await api.get(props.module==='interpretation'?'/interpretation-customer-finance/page':`/business-finance/${props.module}/page`,{params:query,signal:request.signal,timeout:60000});values.push(...data.items);total=data.total;skip+=100}while(skip<total&&!request.signal.aborted);if(current!==sequence)return;rows.value=values;apply();if(props.module!=='translation'){const clients=[...new Set(values.map(row=>row.client_id).filter(Boolean))];try{const boards=[];for(let i=0;i<clients.length;i+=100){const data=await api.get(`/business-finance/document-workspace/${props.module}/progress`,{params:{client_ids:clients.slice(i,i+100)},paramsSerializer:{indexes:null},signal:request.signal,timeout:60000});if(data.warning_client_ids?.length)throw Error('部分历史账单不完整');boards.push(...data.documents)}if(current===sequence){documents.value=boards;known.value=true}}catch(e){if(!request.signal.aborted)progressError.value='有效对账单尚未核对：'+getLocalizedErrorMessage(e,'请重新查询')}}}catch(e){if(current===sequence&&!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'财务流程查询失败')}finally{if(current===sequence)loading.value=false}}
watch(()=>[props.module,JSON.stringify(props.query)],load,{immediate:true})
onBeforeUnmount(()=>{sequence++;controller?.abort();clearTimeout(timer)})
</script>
<style scoped>.finance-process-query{min-width:0}.el-pagination{margin-top:12px}.finance-process-query :deep(.el-table__cell .el-button){white-space:normal}p{font-size:12px;color:var(--el-text-color-secondary)}</style>
