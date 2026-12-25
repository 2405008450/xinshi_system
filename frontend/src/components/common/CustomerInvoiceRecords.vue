<template>
  <section class="customer-invoice-records">
    <h4 v-if="!hideHeading">客户项目开票记录</h4>
    <p v-if="!clientId">保存客户后可查看项目开票记录。</p>
    <template v-else>
      <p class="invoice-record-summary">项目 {{summary.projects||0}} 个 · 需发票 {{summary.required||0}} 个 · 已开 {{summary.issued||0}} 个 · 部分开 {{summary.partial||0}} 个 · 未开 {{summary.unissued||0}} 个 · 无需 {{summary.not_required||0}} 个<span v-if="summary.voided"> · 已作废 {{summary.voided}} 个</span><span v-if="summary.red_credited"> · 已红冲 {{summary.red_credited}} 个</span><span v-if="summary.reissued_void"> · 作废后再开 {{summary.reissued_void}} 个</span><span v-if="summary.reissued_red"> · 红冲后再开 {{summary.reissued_red}} 个</span></p>
      <AppForm data-auto-draft="off" :model="filters" inline class="invoice-record-filters" @submit.prevent="search"><el-form-item label="项目"><el-input v-model="filters.keyword" clearable placeholder="订单号、项目名称" @input="queueSearch" @keyup.enter="search" /></el-form-item><el-form-item v-if="invoiceBuyers" label="开票对象">
        <el-select v-model="filters.buyer" clearable filterable aria-label="开票对象" placeholder="全部" style="width: 205px" @change="search">
          <el-option :label="`客户 · ${buyerLabel(invoiceBuyers.client)}`" value="client" />
          <el-option v-if="invoiceBuyers.sub_clients.length" label="全部子客户" value="sub_clients" />
          <el-option v-for="buyer in invoiceBuyers.sub_clients" :key="buyer.id" :label="buyerLabel(buyer)" :value="buyer.id" />
        </el-select>
      </el-form-item><el-form-item label="是否需发票"><el-select v-model="filters.required" clearable placeholder="全部" style="width:130px" @change="search"><el-option label="需发票" value="yes" /><el-option label="无需发票" value="no" /></el-select></el-form-item><el-form-item label="开票状态"><el-select v-model="filters.status" clearable placeholder="全部" style="width:130px" @change="search"><el-option v-for="item in invoiceStatusOptions" :key="item.value" :value="item.value" :label="item.label" /></el-select></el-form-item><el-form-item><el-button @click="search">查询</el-button><el-button @click="reset">重置</el-button></el-form-item></AppForm>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-table v-loading="loading" :data="rows" border :row-key="row => row.record_key || row.id" max-height="400" empty-text="暂无匹配的项目开票记录">
        <el-table-column prop="order_no" label="订单号" min-width="160">
          <template #default="{row}">
            <div>{{ row.order_no }}</div>
            <el-tag v-if="row.module === 'interpretation'" size="small">口译</el-tag>
            <el-tag v-if="row.special" size="small" type="info">特殊结算</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="project_name" label="项目名称" min-width="180" show-overflow-tooltip /><el-table-column label="开票对象" min-width="145" show-overflow-tooltip>
        <template #default="{ row }">{{ row.sub_client_id ? '子客户' : '客户' }} · {{ row.invoice_buyer_name || '—' }}</template>
      </el-table-column><el-table-column label="账单月份／账期" min-width="220"><template #default="{row}"><ProjectBillingPeriods :value="row" :module="row.module" :editable="canWrite && row.module !== 'interpretation'" @saved="load"/></template></el-table-column><el-table-column label="是否需发票" width="110"><template #default="{row}">{{needLabel(row.invoice_required)}}</template></el-table-column><el-table-column label="发票状态" width="110"><template #default="{row}">{{invoiceStatusLabels[row.invoice_status]||'未开票'}}</template></el-table-column><el-table-column label="开票主体" min-width="120"><template #default="{row}">{{invoiceSubjectLabels[row.invoice_selection?.subject_key]||(row.module==='interpretation'?'-':'未设置')}}</template></el-table-column><el-table-column label="发票类型" min-width="100"><template #default="{row}">{{invoiceTypeLabels[row.invoice_selection?.invoice_type]||(row.module==='interpretation'?'-':'电子普票')}}</template></el-table-column><el-table-column label="详情" fixed="right" width="100"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" :title="`${row.order_no} 发票详情`"><div class="invoice-record-details"><OrderInvoiceSelection v-if="canWrite&&row.invoice_selection" :key="row.id" :row="row" :client-id="clientId" /><el-descriptions :column="2" border size="small"><el-descriptions-item label="订单号">{{row.order_no}}</el-descriptions-item><el-descriptions-item label="是否需发票">{{needLabel(row.invoice_required)}}</el-descriptions-item><el-descriptions-item label="发票状态">{{invoiceStatusLabels[row.invoice_status]||'未开票'}}</el-descriptions-item><el-descriptions-item label="项目计费金额">{{formatFinanceMoney(row.billing_totals,row.module||'translation','-',clientId)}}</el-descriptions-item><el-descriptions-item label="发票截图及备注" :span="2"><ScreenshotText v-if="row.invoice_proofs" :text="row.invoice_proofs" /><span v-else>-</span></el-descriptions-item></el-descriptions></div><template #reference><el-button link type="primary">查看详情</el-button></template></el-popover></template></el-table-column><el-table-column v-if="allowOpen" label="操作" fixed="right" width="80"><template #default="{row}"><span v-if="row.module === 'interpretation'">只读</span><el-button v-else link type="primary" @click="$emit('open-invoice',row)">开具</el-button></template></el-table-column></el-table>
      <el-pagination v-model:current-page="page" v-model:page-size="listPageSize" :page-sizes="[10, 20, 50]" :total="total" layout="sizes, total,prev,pager,next" @current-change="load"  @size-change="page=1;load()"/>
    </template>
  </section>
</template>
<script setup>
import {formatFinanceMoney} from '@/utils/financeAmountDisplay'
import ProjectBillingPeriods from './ProjectBillingPeriods.vue'
import { useFilterSession } from '@/composables/useFilterSession'

const listPageSize = ref(10)
import {reactive,ref,watch,onMounted,onBeforeUnmount} from 'vue'
import AppForm from './AppForm.vue'
import ScreenshotText from './ScreenshotText.vue'
import OrderInvoiceSelection from './OrderInvoiceSelection.vue'
import {invoiceStatusOptions,invoiceStatusLabels} from '@/utils/documentRequirements'
import {buyerLabel,getClientInvoiceRecords,invoiceSubjectLabels,invoiceTypeLabels,connectInvoiceParties,invoicePartiesEvent} from '@/api/invoiceParties'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({clientId:{type:[String,Number],default:''},allowOpen:{type:Boolean,default:true},canWrite:Boolean,hideHeading:Boolean,subClientId:String,invoiceBuyers:Object})
defineEmits(['open-invoice'])
const filters=reactive({keyword:'', buyer:'', required:'',status:''}),rows=ref([]),summary=ref({}),total=ref(0),page=ref(1),loading=ref(false),error=ref('')
useFilterSession("components/common/CustomerInvoiceRecords.vue", { filters, page })

let timer,controller,sequence=0,alive=true
const needLabel=value=>value===null?'待判断':value?'需':'无需'

async function load(){
  if(!props.clientId){rows.value=[];summary.value={};total.value=0;loading.value=false;return}
  controller?.abort()
  controller=new AbortController()
  const seq=++sequence
  loading.value=true
  error.value=''
  try{
    const data=await getClientInvoiceRecords(props.clientId,{
      invoice_buyer:props.subClientId||filters.buyer||undefined,
      keyword:filters.keyword.trim()||undefined,
      required:filters.required==='yes'?true:filters.required==='no'?false:undefined,
      invoice_status:filters.status||undefined,
      skip:(page.value-1)*listPageSize.value,limit:listPageSize.value,
    },{signal:controller.signal})
    if(!alive||seq!==sequence)return
    rows.value=data.items||[]
    summary.value=data.summary||{}
    total.value=data.total||0
    const lastPage=Math.max(1,Math.ceil(total.value/listPageSize.value))
    if(page.value>lastPage){page.value=lastPage;void load()}
  }catch(e){
    if(alive&&seq===sequence&&e.code!=='ERR_CANCELED')error.value=getLocalizedErrorMessage(e,'客户项目发票记录加载失败')
  }finally{if(seq===sequence)loading.value=false}
}
function search(){clearTimeout(timer);page.value=1;void load()}
function queueSearch(value){clearTimeout(timer);controller?.abort();sequence++;if(!value.trim())search();else timer=setTimeout(search,400)}
function reset(){Object.assign(filters,{keyword:'', buyer:'', required:'',status:''});search()}
function changed(event){
  const {kind,clientId}=event.detail||{}
  if(clientId&&String(clientId)!==String(props.clientId))return
  if(event.type==='translation-invoice-changed'||['special-settlement','billing-period','records','client','sub-client-finance'].includes(kind))void load()
}
watch(()=>[props.clientId,props.subClientId],()=>{clearTimeout(timer);controller?.abort();sequence++;search()},{immediate:true})
onMounted(()=>{connectInvoiceParties();window.addEventListener(invoicePartiesEvent,changed);window.addEventListener('translation-invoice-changed',changed)})
onBeforeUnmount(()=>{alive=false;clearTimeout(timer);controller?.abort();sequence++;window.removeEventListener(invoicePartiesEvent,changed);window.removeEventListener('translation-invoice-changed',changed)})
</script>
<style scoped>.customer-invoice-records{margin-top:18px;min-width:0}.customer-invoice-records h4{margin:12px 0}.invoice-record-summary{font-size:12px;color:var(--el-text-color-secondary)}.invoice-record-filters{display:flex;gap:8px;flex-wrap:wrap}.invoice-record-filters :deep(.el-form-item){margin-right:0;margin-bottom:8px}.customer-invoice-records .el-pagination{margin-top:10px;flex-wrap:wrap}.invoice-record-details{max-height:560px;overflow:auto;overflow-wrap:anywhere;white-space:pre-wrap}</style>
