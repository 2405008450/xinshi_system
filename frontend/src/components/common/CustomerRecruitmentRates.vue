<template>
  <section v-loading="loading">
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <p class="sync-warning">保存客户参考价后，自动更新同客户、同职位、同项目子类型、同币种、同计价方式的招聘财务项目；项目保存单价后也会回写这里。人数、实际薪资和总价调整保留。</p>
    <AppForm :model="draft" label-position="top" :disabled="!canWrite||saving" data-auto-draft="off">
      <section v-for="(price,index) in draft.items" :key="index" class="reference-price">
        <div class="reference-fields">
          <el-form-item label="项目子类型"><el-select v-model="price.project_subtype" clearable><el-option v-for="label in ['全职外派','兼职猎头','全职猎头']" :key="label" :value="label"/></el-select></el-form-item>
          <el-form-item label="职位／服务费类型"><el-input v-model="price.direction" maxlength="500" /></el-form-item>
          <el-form-item label="货币"><el-select v-model="price.currency"><el-option v-for="currency in currencies" :key="currency" :value="currency" /></el-select></el-form-item>
          <el-form-item label="计价方式"><el-select v-model="price.salary_pricing"><el-option label="固定金额" :value="false"/><el-option label="薪资倍数" :value="true"/></el-select></el-form-item>
          <template v-if="price.salary_pricing"><el-form-item label="薪资类型"><el-select v-model="price.salary_period"><el-option label="月薪" value="monthly"/><el-option label="年薪" value="annual"/></el-select></el-form-item><el-form-item label="倍数"><el-input-number v-model="price.salary_multiplier" :min="0" :precision="6" :controls="false" /></el-form-item></template>
        </div>
        <TaxPriceFields module="recruitment" :client-id="clientId" v-if="!price.salary_pricing" v-model="price.taxPrices" :show-totals="false" :prefix="`items.${index}.taxPrices`" @change="value=>price.amount=taxUnitAmount(value,price.amount)" />
        <el-form-item v-if="!price.salary_pricing" label="原单价（税口径未确认）"><FinanceNumberInput module="recruitment" :client-id="clientId" kind="unit_price" v-model="price.amount" :min="0" :precision="6" :controls="false" /></el-form-item>
        <el-button v-if="canWrite" link type="danger" @click="draft.items.splice(index,1)">移除参考价</el-button>
      </section>
      <el-button v-if="canWrite" :disabled="draft.items.length>=100" @click="add">新增客户参考价</el-button>
      <el-button v-if="canWrite" type="primary" :loading="saving" @click="save">保存并同步</el-button>
    </AppForm>
  </section>
</template>
<script setup>
import FinanceNumberInput from './FinanceNumberInput.vue'
import {reactive,ref,watch,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {notifyInvoiceParties} from '@/api/invoiceParties'
import AppForm from './AppForm.vue'
import TaxPriceFields from './TaxPriceFields.vue'
import {taxPriceForm,taxPricePayload,taxUnitAmount} from '@/utils/taxPrices'
import {interpretationCurrencies as currencies} from '@/utils/interpretationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({clientId:String,canWrite:Boolean})
const emit=defineEmits(['saved'])
const draft=reactive({version:0,items:[]}),loading=ref(false),saving=ref(false),error=ref('')
let controller
const base=()=>`/business-finance/recruitment/customer/${props.clientId}/reference-prices`
function apply(data){draft.version=data.version;draft.items=(data.items||[]).map(row=>({...row,amount:row.amount==null?undefined:Number(row.amount),salary_multiplier:row.salary_multiplier==null?undefined:Number(row.salary_multiplier),taxPrices:taxPriceForm(row.tax_prices)}))}
function add(){draft.items.push({direction:'',currency:'CNY',unit:'人',amount:undefined,salary_pricing:false,salary_period:'monthly',salary_multiplier:undefined,taxPrices:taxPriceForm()})}
async function load(){controller?.abort();if(!props.clientId)return;const request=controller=new AbortController();loading.value=true;error.value='';try{const data=await api.get(base(),{signal:request.signal});if(!request.signal.aborted)apply(data)}catch(e){if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'客户参考价加载失败')}finally{if(!request.signal.aborted)loading.value=false}}
async function save(){if(saving.value)return;saving.value=true;error.value='';try{const items=draft.items.map(({taxPrices,...row})=>({...row,tax_prices:taxPricePayload(taxPrices),amount:row.amount??null,salary_multiplier:row.salary_multiplier??null}));apply(await api.put(base(),{version:draft.version,items}));notifyInvoiceParties({kind:'records',clientId:props.clientId});emit('saved');ElMessage.success('参考价已保存并同步匹配项目')}catch(e){error.value=getLocalizedErrorMessage(e,'保存失败，请刷新后重试')}finally{saving.value=false}}
watch(()=>props.clientId,load,{immediate:true});onBeforeUnmount(()=>controller?.abort())
</script>
<style scoped>.reference-price{padding:12px 0;border-bottom:1px solid var(--el-border-color);margin-bottom:12px;min-width:0}.reference-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}.reference-fields>.el-form-item{min-width:0}.sync-warning{color:var(--el-color-danger);font-size:13px;overflow-wrap:anywhere}.el-input-number,.el-select{width:100%;max-width:100%}@media(max-width:600px){.reference-fields{grid-template-columns:minmax(0,1fr)}}</style>
