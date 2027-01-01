<template>
  <details v-if="items.length" class="fee-sync">
    <summary>同步其他费用到其他订单</summary>
    <p v-if="dirty">请先保存当前费用，再预览同步。</p>
    <template v-else>
      <fieldset :disabled="busy">
        <legend>选择费用</legend>
        <label v-for="item in items" :key="item.kind"><input type="checkbox" v-model="keys" :value="item.kind"/>{{item.label}} · {{item.currency}} {{item.amount}}</label>
      </fieldset>
      <fieldset :disabled="busy">
        <legend>同步内容</legend>
        <label><input type="radio" v-model="mode" value="prices"/>只同步单价</label>
        <label><input type="radio" v-model="mode" value="items"/>同步整项费用</label>
        <p>{{mode==='prices'?'保留目标工作量和调整。新增快递及自定义费用的工作量为 0，整理和排版默认按目标订单取量。':'包含取量方式、人工工作量、单价、折扣及调整金额。自动取量使用目标订单的工作量。'}}分组合计设置保留。</p>
      </fieldset>
      <fieldset :disabled="busy">
        <legend>同步范围</legend>
        <select v-model="scope" aria-label="费用同步范围">
          <option value="same_month">同客户</option>
          <option v-if="row.subClientId" value="same_sub_client_month">同子客户</option>
          <option value="project_children">本订单各级子订单</option>
        </select>
        <select v-if="!children" v-model="period" aria-label="费用同步月份">
          <option value="same_month">订单所在月</option><option value="previous_month">上个月</option>
          <option value="current_year">今年</option><option value="past_years">往年</option>
        </select>
        <PriceSyncPeriods v-if="chooseMonths" ref="picker" :key="period" :month="row.billingMonth" :choice="period"/>
        <p>按笔译单价的方向、项目子类型、计量单位、统计口径、币种和计价数量匹配。同步到过往订单会影响对账单和付款情况。</p>
        <el-button :disabled="busy||!keys.length||(chooseMonths&&!request.months.length)" @click="preview">预览同步</el-button>
      </fieldset>
      <p role="alert" v-if="error">{{error}}</p>
      <div v-if="result">
        <strong>匹配 {{result.targets.length}} 个订单，请勾选要同步的订单</strong>
        <div class="targets">
          <label v-for="target in result.targets" :key="target.orderId">
            <input type="checkbox" v-model="ids" :disabled="busy" :value="target.orderId"/>
            {{target.orderNo}} · {{target.projectName}}
            <small v-for="change in target.changes" :key="change.label">{{change.label}} · {{describe(change.before)}} → {{describe(change.after)}}</small>
          </label>
        </div>
        <details v-if="result.skipped.length"><summary>跳过 {{result.skipped.length}} 单</summary>
          <div v-for="item in result.skipped" :key="item.orderNo">{{item.orderNo}} · {{item.reason}}</div>
        </details>
        <el-button type="primary" :disabled="busy||!ids.length" @click="apply">确认同步（{{ids.length}} 单）</el-button>
      </div>
    </template>
  </details>
</template>
<script setup>
import {ref,computed,watch} from 'vue'
import {ElMessage} from 'element-plus'
import PriceSyncPeriods from './PriceSyncPeriods.vue'
import {additionalFeeLines} from '@/utils/additionalServiceFees'
import {previewFees,applyFees} from '@/api/translationCustomerFinance'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({row:Object,version:String,dirty:Boolean})
const emit=defineEmits(['synced'])
const items=computed(()=>additionalFeeLines(props.row.additionalFees))
const mode=ref('prices'),keys=ref([]),scope=ref('same_month'),period=ref('same_month'),picker=ref()
const busy=ref(false),error=ref(''),result=ref(null),ids=ref([])
const children=computed(()=>scope.value==='project_children')
const chooseMonths=computed(()=>!children.value&&['current_year','past_years'].includes(period.value))
const request=computed(()=>({order_id:props.row.id,version:props.version,billing_month:props.row.billingMonth||null,
  keys:[...keys.value],mode:mode.value,scope:scope.value,period:children.value?'same_month':period.value,
  months:chooseMonths.value?picker.value?.months||[]:[]}))
watch([request,()=>props.dirty],()=>{result.value=null;ids.value=[];error.value=''})
function describe(item){
 if(item?.amount==null)return '未填写'
 const unit=({documents:'份',pages:'页'})[item.unit]||item.unit
 const prices=item.taxPrices||{}
 const excl=prices.unitPriceExclTax??(item.taxBasis!=='incl_tax'?item.amount:'—')
 const incl=prices.unitPriceInclTax??(item.taxBasis==='incl_tax'?item.amount:'—')
 return item.currency+' 未税/含税 '+excl+'/'+incl+' 每'+unit+' · '+(item.quantityMode==='manual'?(item.quantityOverride??'待补')+unit:'自动取量')+' · '+(item.discount??100)+'% · 调整 '+(item.excl??'—')+'/'+(item.incl??'—')
}
async function preview(){
 const data=request.value
 busy.value=true;error.value='';ids.value=[];result.value=null
 try{
  const response=await previewFees(props.row.rootId||props.row.id,data)
  if(data===request.value&&!props.dirty)result.value=response
 }catch(e){error.value=getLocalizedErrorMessage(e,'费用预览失败')}
 finally{busy.value=false}
}
async function apply(){
 if(busy.value||!result.value||!ids.value.length)return
 busy.value=true;error.value=''
 try{
  const saved=await applyFees(props.row.rootId||props.row.id,{...request.value,target_ids:ids.value,token:result.value.token})
  result.value=null;ElMessage.success('已同步 '+saved.updatedOrders+' 个订单');emit('synced')
 }catch(e){error.value=getLocalizedErrorMessage(e,'费用同步失败，请重新预览')}
 finally{busy.value=false}
}
</script>
<style scoped>
.fee-sync{margin:12px 0;line-height:1.65;overflow-wrap:anywhere}
summary{cursor:pointer;font-weight:600}
fieldset{border:1px solid var(--el-border-color);border-radius:6px;margin:8px 0;min-width:0}
label,select{display:inline-block;margin:4px 12px 4px 0}
select{padding:6px;background:white;max-width:100%;border:1px solid var(--el-border-color);border-radius:4px}
.targets{max-height:260px;overflow:auto}
.targets label,small{display:block}
[role=alert]{color:var(--el-color-danger)}
</style>
