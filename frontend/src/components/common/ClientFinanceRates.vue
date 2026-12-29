<template>
  <el-card class="client-finance-rates" shadow="never" :class="{'is-folded':!open}">
    <template #header>
      <SectionToggleTitle :expanded="open" @toggle="open=!open"><strong>客户单价</strong></SectionToggleTitle>
    </template>
    <div v-if="mounted" v-show="open" class="rate-body">
      <template v-if="module==='translation'">
        <CustomerTranslationRates :client-id="clientId" :can-write="canWrite" :open-on-mount="openRates" @saved="changed" />
        <CustomerRateDifferences :module="module" :client-id="clientId" :revision="revision" @saved="changed" />
      </template>
      <InterpretationFinanceEditor v-else-if="module==='interpretation'" scope="client" :target-id="clientId"
        :can-write="canWrite" @saved="changed" />
      <CustomerAnnotationRates v-else-if="module==='annotation'" :client-id="clientId" :can-write="canWrite" />
      <p v-else-if="module==='development'">按项目合同或里程碑单独报价，请在下方项目财务中维护单价和验收工作量。</p>
      <CustomerRecruitmentRates v-else :client-id="clientId" :can-write="canWrite" @saved="changed" />
      <el-card v-if="subClients.length" shadow="never" :class="{'is-folded':!childOpen}">
        <template #header>
          <SectionToggleTitle :expanded="childOpen" @toggle="childOpen=!childOpen"><strong>子客户单价</strong></SectionToggleTitle>
        </template>
        <div v-if="childOpen" class="rate-body">
          <el-select v-model="childId" aria-label="子客户单价对应子客户" placeholder="选择子客户" filterable class="child-select">
            <el-option v-for="child in subClients" :key="child.id" :value="child.id" :label="buyerLabel(child)" />
          </el-select>
          <div v-if="module==='translation' && childId" :key="childId" class="rate-body">
            <small>项目优先采用子客户的匹配单价。单独填写且不同的项目单价可在差异中确认同步。</small>
            <CustomerTranslationRates :client-id="clientId" :sub-client-id="childId" :can-write="canWrite"
              button-label="子客户语种单价" @saved="changed" />
            <CustomerRateDifferences :module="module" :client-id="clientId" :sub-client-id="childId"
              :revision="revision" @saved="changed" />
          </div>
          <template v-else-if="childId">
            <small>以下单价来自该子客户的项目。请在对应项目的「价格与付款」中调整。</small>
            <el-alert v-if="error" :title="error" type="error" :closable="false">
              <el-button link @click="retry++">重新加载</el-button>
            </el-alert>
            <el-table v-else v-loading="loading" :data="rates" empty-text="该子客户暂无已登记的项目单价" max-height="420">
              <el-table-column prop="order_no" label="订单号" min-width="150" />
              <el-table-column prop="project_name" label="项目名称" min-width="160" show-overflow-tooltip />
              <el-table-column prop="direction" :label="directionLabel" min-width="150" />
              <el-table-column prop="unit" label="单位" min-width="80" />
              <el-table-column prop="currency" label="币种" min-width="80" />
              <el-table-column v-for="[key,label] in priceColumns" :key="key" :label="label" min-width="116">
                <template #default="{row}">{{formatFinanceUnitPrice(row[key],module,'-',clientId)}}</template>
              </el-table-column>
              <el-table-column v-if="module==='recruitment'" prop="pricing" label="计价方式" min-width="130" />
            </el-table>
          </template>
        </div>
      </el-card>
    </div>
  </el-card>
</template>

<script setup>
import {computed,ref,watch} from 'vue'
import {buyerLabel} from '@/api/invoiceParties'
import {readSubClientProjectRates} from '@/api/interpretationSettlementSettings'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import SectionToggleTitle from './SectionToggleTitle.vue'
import CustomerTranslationRates from './CustomerTranslationRates.vue'
import CustomerRateDifferences from './CustomerRateDifferences.vue'
import InterpretationFinanceEditor from './InterpretationFinanceEditor.vue'
import CustomerAnnotationRates from './CustomerAnnotationRates.vue'
import CustomerRecruitmentRates from './CustomerRecruitmentRates.vue'

const props=defineProps({module:String,clientId:[String,Number],canWrite:Boolean,subClients:Array,openRates:Boolean,revision:Number})
const emit=defineEmits(['saved','expand'])
const changed=()=>emit('saved')
const open=ref(props.openRates),mounted=ref(false),childOpen=ref(false),childId=ref('')
const rates=ref([]),loading=ref(false),error=ref(''),retry=ref(0)
const directionLabel=computed(()=>({interpretation:'口译方向',annotation:'标注类型 / 语种',recruitment:'职位 / 服务费类型',development:'服务内容'})[props.module])
const priceColumns=[['excl_tax','不含税单价'],['incl_tax','含税单价'],['amount','未区分税口径']]
watch(open,value=>{
  if(value && !mounted.value){mounted.value=true;emit('expand')}
},{immediate:true})
watch(()=>props.subClients,list=>{
  if(!list.some(child=>child.id===childId.value))childId.value=list[0]?.id||''
},{immediate:true})
watch(()=>[childOpen.value,childId.value,props.revision,retry.value],async ([expanded,id],_,onCleanup)=>{
  if(!expanded||!id||props.module==='translation')return
  const request=new AbortController()
  onCleanup(()=>request.abort())
  rates.value=[]
  loading.value=true
  error.value=''
  try{
    const result=await readSubClientProjectRates(props.clientId,id,props.module,request.signal)
    if(!request.signal.aborted)rates.value=result
  }catch(e){
    if(!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'子客户项目单价加载失败')
  }finally{if(!request.signal.aborted)loading.value=false}
})
</script>

<style scoped>
.rate-body{display:grid;gap:12px;grid-template-columns:minmax(0,1fr)}
.child-select{width:min(360px,100%)}
.is-folded > :deep(.el-card__body){display:none}
.is-folded > :deep(.el-card__header){border-bottom:0}
</style>
