<template><details :open="initialOpen" class="candidate-salary" @toggle="loadWhenOpen"><summary>{{info.dispatch||dispatch?'月薪':'月薪／年薪'}}</summary><div v-loading="loading"><el-alert v-if="error" :title="error" type="error" :closable="false"/><AppForm v-if="loaded" :model="form" label-position="top" :disabled="!canWrite||saving||!!info.payment">
  <DispatchSalaryFields v-if="info.dispatch" ref="salaryFields" v-model="plan" :currency="form.currency"/>
  <div :class="{'salary-row':!info.dispatch}">
    <template v-if="!info.dispatch">
    <el-form-item ref="monthly" label="月薪"><el-input-number v-model="form.monthly_salary" :min="0" :precision="2" :controls="false" placeholder="填写月薪"/></el-form-item>
    <el-form-item ref="annual" label="年薪"><el-input-number v-model="form.annual_salary" :min="0" :precision="2" :controls="false" placeholder="填写年薪"/></el-form-item>
    </template>
    <el-form-item label="货币"><el-select v-model="form.currency"><el-option v-for="code in ['CNY','USD','EUR','HKD','GBP','JPY']" :key="code" :value="code"/></el-select></el-form-item>
  </div>
</AppForm><small v-if="updatedAt">更新于 {{formatBusinessDateTimeMinute(updatedAt)}}</small><el-button v-if="canWrite&&!info.payment" type="primary" :loading="saving" :disabled="loading||!loaded" @click="save">保存薪资</el-button><el-button v-if="error" @click="load">重新加载</el-button><template v-if="info.dispatch">
    <el-button v-if="canWrite" :disabled="!info.month||!!info.payment||saving" @click="startRequest">付款请求</el-button>
    <small v-if="!info.month">仅月度子订单可发起付款请求</small>
    <el-button v-if="info.payment" link :type="info.payment.paid?'success':'primary'" @click="details">{{info.payment.paid?'已付款':'已申请 · 未付'}} · 查看详情</el-button>
    <el-button v-if="info.payment" link @click="load">刷新状态</el-button>
    <DispatchPaymentDialog v-if="dialog" v-model="dialog" :request="!info.payment" :row="dialogRow" @saved="info.payment=$event"/>
  </template></div></details></template>
<script setup>
import {focusFormTarget,scrollFormTarget} from '@/utils/formNavigation'
import DispatchPaymentDialog from './DispatchPaymentDialog.vue'
import DispatchSalaryFields from './DispatchSalaryFields.vue'
import {salaryForm,breakdown} from '@/utils/dispatchSalary'
import {subscribe} from '@/utils/realtimeSocket'
import {reactive,ref,watch,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
const props=defineProps({dispatch:Boolean,candidateName:String,candidateId:{type:String,required:true},canWrite:Boolean,initialOpen:Boolean,focusPeriod:String}),form=reactive({monthly_salary:undefined,annual_salary:undefined,currency:'CNY'}),loading=ref(false),saving=ref(false),loaded=ref(false),error=ref(''),updatedAt=ref('');let revision=0
const emit=defineEmits(['saved'])
const monthly=ref(),annual=ref(),salaryFields=ref(),info=ref({}),plan=ref({}),dialog=ref(false),dialogRow=ref({})
let baseline=''
onBeforeUnmount(subscribe('notification',({notification}={})=>{
  if(notification?.notification_type==='dispatch_paid' && info.value.payment?.id===notification.related_entity_id)void load()
}))
function startRequest(){
  if(!info.value.monthly_salary||Number(info.value.monthly_salary)<=0||baseline!==JSON.stringify([plan.value,form.currency]))return ElMessage.warning('请先保存有效的人选月薪')
  dialogRow.value={...info.value,id:props.candidateId,candidate_name:props.candidateName,amount:info.value.monthly_salary}
  dialog.value=true
}
async function details(){
  await load()
  if(info.value.payment&&!error.value){dialogRow.value=info.value.payment;dialog.value=true}
}
watch(()=>[props.focusPeriod,loaded.value],([period,ready])=>{
  if(!period||!ready)return
  const target=salaryFields.value?.root?.querySelector('.el-input-number')||(period==='annual'?annual:monthly).value?.$el
  scrollFormTarget(target)
  if(props.canWrite)focusFormTarget(target)
},{flush:'post'})
function apply(data){
  info.value=data
  plan.value=salaryForm(data.dispatch_salary,data.monthly_salary)
  baseline=JSON.stringify([plan.value,data.currency])
  Object.assign(form,{monthly_salary:data.monthly_salary==null?undefined:Number(data.monthly_salary),annual_salary:data.annual_salary==null?undefined:Number(data.annual_salary),currency:data.currency});revision=data.revision;updatedAt.value=data.updated_at;loaded.value=true}
async function load(){loading.value=true;error.value='';try{apply(await api.get(`/projects/recruitment/candidates/${props.candidateId}/salary`))}catch(e){error.value=e.detail||'薪资读取失败'}finally{loading.value=false}}
function loadWhenOpen(event){if(event.target.open&&!loaded.value)void load()}
async function save(){
  if(info.value.dispatch&&breakdown(plan.value).total==null)return ElMessage.warning('请完整填写月薪和加班费')
  saving.value=true;try{apply(await api.put(`/projects/recruitment/candidates/${props.candidateId}/salary`,info.value.dispatch?{revision,currency:form.currency,dispatch_salary:plan.value}:{revision,...form,monthly_salary:form.monthly_salary??null,annual_salary:form.annual_salary??null}));error.value='';emit('saved');ElMessage.success('薪资已保存')}catch(e){error.value=e.detail||'薪资保存失败'}finally{saving.value=false}}
</script>
<style scoped>summary{cursor:pointer;font-weight:600;margin:12px 0}.candidate-salary{min-width:0}
.salary-row {
  display: grid;
  grid-template-columns: minmax(112px,1fr) minmax(112px,1fr) minmax(98px,0.55fr);
  gap: 12px;
  overflow-x: auto;
}
.salary-row > .el-form-item { min-width: 0; margin-right: 0; }
.el-input-number,.el-select{width:100%}small{display:block;color:#64748b;margin-bottom:8px}</style>
