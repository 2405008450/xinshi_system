<template><div class="interpreter-arrangement-fields"><el-form-item label="口译方向" :prop="`${prefix}.languageIds`" :rules="[{type:'array',required:!!row.translatorId,min:1,message:'请选择译员承担的口译方向',trigger:'change'}]"><el-select :model-value="directionKey" placeholder="无法自动匹配时请人工选择" @update:model-value="row.languageIds=String($event||'').split('|').filter(Boolean)"><el-option v-for="direction in directions" :key="direction.languageIds.join('|')" :value="direction.languageIds.join('|')" :label="direction.label"/></el-select><small v-if="matching">正在根据母语、第一外语匹配…</small><small v-else-if="directions.length>1&&!row.languageIds?.length">未找到唯一匹配方向，请人工选择。</small></el-form-item><section class="arrangement-pricing-region" data-dialog-field-search-group data-dialog-field-search-group-title="组合单价"><InterpretationCombinationRates v-model="row.rates" :directions="selectedDirections" :prefix="`${prefix}.rates`"><template #hint><p class="arrangement-pricing-hint">同一口译方向可添加多行，组合月、周、天、半天、小时；金额按单价 × 数量累计，币种分别统计。</p></template></InterpretationCombinationRates></section><section class="arrangement-overtime-region" data-dialog-field-search-group data-dialog-field-search-group-title="加班费"><h3>加班费</h3><el-form-item :prop="`${prefix}.hasOvertime`"><el-checkbox v-model="row.hasOvertime">有加班费</el-checkbox></el-form-item><InterpretationOvertimeFields v-if="row.hasOvertime" v-model="row.overtime" :rates="row.rates" :directions="selectedDirections" :prefix="`${prefix}.overtime`"/></section><InterpreterCostSummary :totals="pricingTotals" title="该译员费用小计" description="组合单价合计（含已设置的折扣或调整）＋加班费。" /><el-form-item label="译员简历路径" :data-dialog-field-search-label="'译员简历路径'"><div class="interpreter-resume-path"><ReadonlyField :model-value="resumePath" :source="row.translatorId?'auto':'locked'" :placeholder="!row.translatorId?'请先选择译员':matching?'正在同步简历路径…':profileError?'简历路径读取失败':'人才总库暂未填写简历路径'" tooltip="从人才总库自动同步，可选中复制" /><PathActionButtons :disabled="!resumePath" @open="emit('open-path',resumePath)" @copy="emit('copy-path',resumePath)" /></div><small v-if="profileError">简历路径同步失败，<el-button link type="primary" @click="loadProfile(row.translatorId)">重新同步</el-button></small></el-form-item><el-form-item label="译员合同路径" :prop="`${prefix}.contractPath`"><PathInput v-model="row.contractPath" placeholder="填写此译员已签署合同的路径" @open="emit('open-path',row.contractPath)" @copy="emit('copy-path',row.contractPath)"/></el-form-item><details v-if="row.cancellationIssues?.length"><summary>取消相关问题（{{row.cancellationIssues.length}}）</summary><div v-for="(issue,index) in row.cancellationIssues" :key="index"><strong>{{issue.reason_path.join(' / ')}}</strong><p>{{issue.explanation}}</p><ScreenshotText :text="issue.note||''"/></div></details><el-form-item label="备注" :prop="`${prefix}.assignmentNote`"><el-input v-model="row.assignmentNote" type="textarea" :rows="3" maxlength="10000" placeholder="填写该译员的安排备注（选填）" /></el-form-item><details><summary>客户评价/备注</summary><el-form-item label="客户评价" :prop="`${prefix}.customerRating`"><el-select v-model="row.customerRating" clearable><el-option v-for="rating in ratingOptions" :key="rating.value" :label="rating.label" :value="rating.value"/></el-select></el-form-item><el-form-item label="客户评价/备注" :prop="`${prefix}.evaluationNote`"><el-input v-model="row.evaluationNote" type="textarea" :rows="2"/></el-form-item></details></div></template>
<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import api from '@/api'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import InterpreterCostSummary from '@/components/interpretation/InterpreterCostSummary.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import PathActionButtons from '@/components/common/PathActionButtons.vue'
import PathInput from '@/components/common/PathInput.vue'
import InterpretationOvertimeFields from '@/components/common/InterpretationOvertimeFields.vue'
import {interpreterPricingForm,interpreterPricingTotals} from '@/utils/interpreterPricing'
import InterpretationCombinationRates from '@/components/common/InterpretationCombinationRates.vue'
import {ratingOptions} from '@/utils/interpretationProjectDetail'
import {taxPriceForm} from '@/utils/taxPrices'
const emit=defineEmits(['open-path','copy-path'])
const row=defineModel({type:Object,required:true})
const props=defineProps({directions:{type:Array,default:()=>[]},prefix:String})
Object.assign(row.value,interpreterPricingForm(row.value))
row.value.assignmentNote??=''
row.value.languageIds=(row.value.languageIds||[]).filter(Boolean);row.value.contractPath??='';row.value.rates??=[]
for(const rate of row.value.rates){if(!rate.taxPrices)rate.taxPrices=taxPriceForm(rate.tax_prices);for(const key of ['amount','quantity','hours'])if(rate[key]!=null&&typeof rate[key]!=='number')rate[key]=Number(rate[key])}
const pricingTotals=computed(()=>interpreterPricingTotals(row.value))
const directionKey=computed(()=>row.value.languageIds?.join('|')||'')
const selectedDirections=computed(()=>props.directions.filter(direction=>direction.languageIds.join('|')===directionKey.value))
const matching=ref(false),profile=ref(null),profileError=ref(false);let seq=0,controller
const resumePath=computed(()=>String(profile.value?.resume_path??profile.value?.resumePath??row.value.resumePath??'').trim())
function match(){
 if(!props.directions.length)return
 if(props.directions.length===1){if(directionKey.value!==props.directions[0].languageIds.join('|'))row.value.languageIds=[...props.directions[0].languageIds];return}
 if(props.directions.some(direction=>direction.languageIds.join('|')===directionKey.value))return
 const skills=profile.value?.language_skills||[],foreign=skills.filter(item=>item.role==='foreign'),first=Math.min(...foreign.map(item=>item.priority))
 const ids=new Set(skills.filter(item=>item.role==='native'||item.role==='foreign'&&item.priority===first).map(item=>item.language_id))
 const options=props.directions.filter(direction=>direction.languageIds.every(id=>ids.has(id)))
 const next=options.length===1?options[0].languageIds:[]
 if(directionKey.value!==next.join('|'))row.value.languageIds=[...next]
}
async function loadProfile(id){
 const current=++seq;controller?.abort();profile.value=null;profileError.value=false;matching.value=false
 if(!id)return
 matching.value=true;controller=new AbortController()
 try{
  const data=await api.get(`/talent-options/profile/${id}`,{signal:controller.signal})
  if(current===seq&&row.value.translatorId===id){profile.value=data;row.value.resumePath=data.resume_path??data.resumePath??'';match()}
 }catch{
  if(current===seq){profileError.value=true;match()}
 }finally{if(current===seq)matching.value=false}
}
watch(()=>row.value.translatorId,(id,previous)=>{
 if(previous&&previous!==id){row.value.languageIds=[];row.value.rates=[];row.value.hasOvertime=false;row.value.overtime=null;row.value.contractPath='';row.value.resumePath=''}
 if(!id)row.value.resumePath=''
 void loadProfile(id)
},{immediate:true,flush:'sync'})
watch(()=>props.directions,match,{deep:true});onBeforeUnmount(()=>{seq++;controller?.abort()})
</script>
<style scoped>.interpreter-arrangement-fields{margin-top:10px}.el-select{width:100%}small{font-size:12px;color:var(--el-text-color-secondary)}summary{cursor:pointer;margin:12px 0}details .el-form-item{margin-top:12px}.interpreter-arrangement-fields :deep(.el-form-item__label){width:82px!important}.interpreter-arrangement-fields :deep(.el-form-item__content){margin-left:0!important;min-width:0}.interpreter-arrangement-fields :deep(.interpretation-combination-rates .el-form-item__label){width:auto!important}</style>

<style scoped>.arrangement-pricing-region,.arrangement-overtime-region{border:1px solid var(--el-border-color);border-radius:8px;margin:16px 0;padding:14px;min-width:0}.arrangement-overtime-region h3{font-size:14px;font-weight:700;margin:0 0 12px}.arrangement-pricing-hint{font-size:12px;color:var(--el-text-color-secondary);line-height:1.6}</style>

<style scoped>
.interpreter-resume-path{display:flex;align-items:center;width:100%;min-width:0;gap:6px}
.interpreter-resume-path :deep(.el-input){flex:1;min-width:0}
</style>
