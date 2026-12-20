<template>
 <div class="business-inline-rates">
  <template v-if="row.price_aggregate">按子订单汇总</template>
  <template v-else-if="row.payload.settlement.pricing_mode==='fixed'">在总价／项目金额列填写固定收费</template>
  <template v-else>
   <div v-for="(rate,index) in state.draft.rates" :key="index" class="inline-business-rate">
    <small v-if="personalRate(rate)">{{people(rate)[0]?.name}}</small>
    <template v-if="field==='price'">
     <el-select v-if="module==='annotation'&&row.pricing_scope_choices?.length" :model-value="scopeKey(rate)" size="small" aria-label="项目子类型及语种" :disabled="locked" @change="bindScope(rate,$event)"><el-option v-for="scope in row.pricing_scope_choices" :key="scopeKey(scope)" :value="scopeKey(scope)" :label="scope.label"/></el-select><el-select v-else-if="module==='annotation'" v-model="rate.project_type" size="small" aria-label="项目子类型" placeholder="项目子类型" :disabled="locked" @change="saveRate(rate)"><el-option v-for="option in types" :key="option.value" v-bind="option"/></el-select>
     <ReadonlyField v-if="module==='annotation'&&row.pricing_scope_choices?.length" :model-value="rate.direction" source="auto"/><el-input v-else-if="module!=='recruitment'" v-model="rate.direction" size="small" :aria-label="'收费类型 '+(index+1)" placeholder="收费类型" :disabled="locked" @blur="saveRate(rate)" @keyup.enter="saveRate(rate)"/>
     <span v-if="rate.dispatch_salary">客户薪资 {{rate.currency}} {{rate.amount}}／人（含加班费）</span>
     <template v-else-if="module==='recruitment'&&state.draft.salary_pricing">
      <el-select v-model="rate.salary_period" size="small" aria-label="薪资类型" :disabled="locked" @change="saveRate(rate)"><el-option label="月薪" value="monthly"/><el-option label="年薪" value="annual"/></el-select>
      <ReadonlyField :model-value="formatFinanceAmount(rate.salary_basis,module,null,'候选人薪资待填写','total',row)" source="auto"/>
      <label>倍数<el-input-number v-model="rate.salary_multiplier" :precision="6" :min="0" :controls="false" :disabled="locked" aria-label="薪资倍数" @blur="saveRate(rate)" @keyup.enter="saveRate(rate)"/></label>
      <el-button v-for="person in people(rate)" :key="person.id" link type="primary" @click="emit('candidates',{...rate,salary_candidate_ids:[person.id]})">{{person.name}}</el-button>
     </template>
     <template v-else>
      <el-select v-model="rate.currency" size="small" aria-label="单价币种" :disabled="locked" @change="saveRate(rate)"><el-option v-for="code in currencies" :key="code" :value="code"/></el-select>
      <el-select v-if="module==='annotation'" v-model="rate.unit" size="small" aria-label="计价单位" filterable allow-create :disabled="locked" @change="saveRate(rate)"><el-option v-for="unit in units" :key="unit" :value="unit"/></el-select><ReadonlyField v-else model-value="人" source="auto"/>
      <label v-if="state.draft.settlement.tax_basis==='legacy'">原单价（税口径未确认）<FinanceNumberInput :module="module" :client-id="row.client_id" kind="unit_price" v-model="rate.amount" :precision="6" :min="0" :controls="false" :disabled="locked" aria-label="原客户单价" @blur="saveRate(rate)"/></label>
      <label>不含税<FinanceNumberInput :module="module" :client-id="row.client_id" kind="unit_price" v-model="rate.taxPrices.unitPriceExclTax" :precision="6" :min="0" :controls="false" :disabled="locked" :aria-label="'不含税客户单价 '+(index+1)" @blur="saveRate(rate)" @keyup.enter="saveRate(rate)"/></label>
      <label>含税<FinanceNumberInput :module="module" :client-id="row.client_id" kind="unit_price" v-model="rate.taxPrices.unitPriceInclTax" :precision="6" :min="0" :controls="false" :disabled="locked" :aria-label="'含税客户单价 '+(index+1)" @blur="saveRate(rate)" @keyup.enter="saveRate(rate)"/></label>
     </template>
     <div v-if="!rate.dispatch_salary&&!personalRate(rate)" class="inline-business-actions"><el-button v-if="index===state.draft.rates.length-1&&canAdd" link type="primary" :disabled="locked||state.draft.rates.length>=100" @click="add">新增明细</el-button><el-button link type="danger" :disabled="locked" @click="remove(index)">移除明细</el-button></div>
    </template>
    <template v-else><small>明细 {{index+1}} · {{rate.direction||'收费类型待填写'}}</small><ReadonlyField v-if="module==='recruitment'&&(state.draft.salary_pricing||rate.dispatch_salary||personalRate(rate))" :model-value="String(rate.quantity??0)+' 人'" source="auto"/><label v-else><el-input-number v-model="rate.quantity" :precision="module==='recruitment'?0:4" :min="0" :controls="false" :disabled="locked" :aria-label="(module==='recruitment'?'人数 ':'验收工作量 ')+(index+1)" @blur="saveRate(rate)" @keyup.enter="saveRate(rate)"/>{{module==='recruitment'?'人':rate.unit}}</label><el-button v-if="module==='recruitment'&&rate.salary_candidate_ids?.length" link @click="emit('candidates',rate)">查看候选人</el-button></template>
   </div>
   <el-button v-if="canAdd&&!state.draft.rates.length" link type="primary" :disabled="locked||state.draft.rates.length>=100" @click="add">新增明细</el-button>
  </template>
  <small v-if="state.saving">正在保存…</small><div v-if="state.error" class="inline-business-error">{{state.error}}<el-button link @click="save">重试保存</el-button><el-button link @click="emit('reload')">放弃修改并重新加载</el-button></div>
 </div>
</template>
<script setup>
import FinanceNumberInput from '@/components/common/FinanceNumberInput.vue'
import {formatFinanceAmount} from '@/utils/financeAmountDisplay'
import {computed} from 'vue'
import ReadonlyField from './ReadonlyField.vue'
import {annotationProjectTypeOptions as types} from '@/utils/annotationCatalog'
const props=defineProps({row:Object,state:Object,module:String,field:{type:String,default:'price'},disabled:Boolean})
const emit=defineEmits(['commit','reload','candidates'])
const locked=computed(()=>props.disabled||props.state.saving)
const canAdd=computed(()=>props.field==='price'&&!(props.module==='recruitment'&&props.state.draft.salary_pricing&&props.row.candidate_salaries?.length))
const currencies=['CNY','USD','EUR','HKD','GBP','JPY','KRW','AUD','CAD','SGD'],units=['条','个','项','字','页','份','秒','分钟','小时','天','人']
const personalRate=rate=>props.row.project_subtype==='全职外派'&&rate.salary_candidate_ids?.length===1
const people=rate=>(props.row.candidate_salaries||[]).filter(person=>rate.salary_candidate_ids?.includes(person.id))
const scopeKey=row=>JSON.stringify([row.project_type||'',row.source_language_id||'',row.target_language_id||''])
function bindScope(rate,key){const scope=props.row.pricing_scope_choices.find(item=>scopeKey(item)===key);if(scope){Object.assign(rate,scope,{direction:scope.label});delete rate.label;delete rate.language_display;saveRate(rate)}}
function save(){emit('commit')}
function saveRate(rate){const previous=JSON.parse(props.state.baseline).rates[props.state.draft.rates.indexOf(rate)];if(previous&&(['quantity','amount','currency','unit'].some(key=>previous[key]!==rate[key])||['unitPriceExclTax','unitPriceInclTax'].some(key=>previous.taxPrices?.[key]!==rate.taxPrices?.[key]))){delete rate.taxPrices.totalExclTax;delete rate.taxPrices.totalInclTax}save()}
function add(){props.state.draft.rates.push({project_type:null,direction:props.module==='recruitment'?'招聘服务费':'标注服务费',currency:'CNY',unit:props.module==='recruitment'?'人':'条',quantity:null,amount:null,taxPrices:{},...(props.module==='annotation'&&props.row.pricing_scope_choices?.length?{project_type:props.row.pricing_scope_choices[0].project_type,source_language_id:props.row.pricing_scope_choices[0].source_language_id,target_language_id:props.row.pricing_scope_choices[0].target_language_id,direction:props.row.pricing_scope_choices[0].label}:{})});save()}
function remove(index){props.state.draft.rates.splice(index,1);save()}
</script>
<style scoped>.business-inline-rates{display:grid;gap:8px;min-width:0}.inline-business-rate{display:grid;gap:6px;padding:8px 0;border-bottom:1px dashed var(--el-border-color)}.inline-business-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.inline-business-actions>.el-button{margin:0}.inline-business-actions>.el-button:last-child{margin-left:auto}.inline-business-rate label{display:grid;gap:4px;font-size:12px}.inline-business-rate :deep(.el-input-number),.inline-business-rate :deep(.el-select){width:100%}.inline-business-error{color:var(--el-color-danger);font-size:12px;white-space:normal}</style>
