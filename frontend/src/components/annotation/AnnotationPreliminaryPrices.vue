<template>
  <div class="annotation-preliminary-price-groups" data-dialog-field-search-group data-dialog-field-search-group-title="客户单价（初步）">
    <p v-if="!scopes.length">请先在上方登记项目子类型和语种，再添加初步报价。</p>
    <section v-for="scope in scopes" :key="scope.key" class="price-card">
      <div class="repeat-title"><strong>{{scope.typeLabel}} · {{scope.languageLabel}}</strong><el-button type="primary" plain @click="add(scope)">添加报价</el-button></div>
      <p v-if="!entries(scope).length">此组合暂无初步报价。</p>
      <div v-for="entry in entries(scope)" :key="entry.index" class="preliminary-price-entry">
        <div class="repeat-title"><span>报价 {{entry.index+1}} · {{scope.typeLabel}} · {{scope.languageLabel}}</span><el-button link type="danger" @click="remove(entry.index)">删除</el-button></div>
        <p v-if="entry.row.amount!=null&&!taxPriceSummary(entry.row.taxPrices)">原单价（税口径未确认）：{{unitText(entry.row.amount)}}</p>
        <TaxPriceFields module="annotation" :client-id="clientId" v-model="entry.row.taxPrices" :prefix="`priceItems.${entry.index}.taxPrices`" @change="value=>entry.row.amount=taxUnitAmount(value,entry.row.amount)"/>
        <el-row :gutter="12">
          <el-col :xs="24" :md="6"><el-form-item label="币种"><el-select v-model="entry.row.currency" clearable><el-option v-for="option in currencyOptions" :key="option.value" :label="option.symbol" :value="option.value">{{option.symbol}} {{option.name}}</el-option></el-select></el-form-item></el-col>
          <el-col :xs="24" :md="6"><el-form-item label="单位"><el-input v-model="entry.row.unit" placeholder="条/小时/分钟等"/></el-form-item></el-col>
          <el-col :xs="24" :md="12"><el-form-item label="备注"><el-input v-model="entry.row.remarks"/></el-form-item></el-col>
        </el-row>
      </div>
    </section>
    <section v-if="unmatched.length" class="price-card">
      <el-alert title="原报价的关联需要确认，请将每条报价关联到上方登记的一组项目子类型与语种，或删除不再使用的报价。" type="warning" :closable="false"/>
      <div v-for="entry in unmatched" :key="entry.index" class="preliminary-price-entry">
        <p>报价 {{entry.index+1}}：{{taxPriceSummary(entry.row.taxPrices,entry.row.currency||'未填币种',entry.row.unit||'未填单位',true,priceText)||`${entry.row.currency||'未填币种'} ${unitText(entry.row.amount)} / ${entry.row.unit||'未填单位'}`}}</p>
        <el-button v-for="scope in scopes" :key="scope.key" @click="bind(entry.row,scope)">关联至 {{scope.typeLabel}} · {{scope.languageLabel}}</el-button>
        <el-button link type="danger" @click="remove(entry.index)">删除报价</el-button>
      </div>
    </section>
  </div>
</template>
<script setup>
import {computed,watch} from 'vue'
import TaxPriceFields from '@/components/common/TaxPriceFields.vue'
import {formatFinanceTaxPrice,formatFinanceUnitPrice} from '@/utils/financeAmountDisplay'
import {taxPriceForm,taxPriceSummary,taxUnitAmount} from '@/utils/taxPrices'
const unitText=amount=>formatFinanceUnitPrice(amount,'annotation','未填单价',props.clientId)
const priceText=(amount,key)=>formatFinanceTaxPrice(amount,'annotation',key,props.clientId)
const props=defineProps({clientId:[String,Number],projectTypes:{type:Array,default:()=>[]},languages:{type:Array,default:()=>[]},currencyOptions:{type:Array,default:()=>[]}})
const prices=defineModel({type:Array,default:()=>[]})
const scopes=computed(()=>props.projectTypes.flatMap(type=>props.languages.map(language=>({key:`${type.value}|${language.key}`,type:type.value,typeLabel:type.label,language:language.key,languageLabel:language.label}))))
const matches=(row,scope)=>row.projectType===scope.type&&row.languageKey===scope.language
const entries=scope=>prices.value.map((row,index)=>({row,index})).filter(entry=>matches(entry.row,scope))
const unmatched=computed(()=>prices.value.map((row,index)=>({row,index})).filter(entry=>!scopes.value.some(scope=>matches(entry.row,scope))))
function bind(row,scope){row.projectType=scope.type;row.languageKey=scope.language}
function add(scope){prices.value=[...prices.value,{projectType:scope.type,languageKey:scope.language,amount:null,taxPrices:taxPriceForm(),currency:'CNY',unit:'',remarks:''}]}
function remove(index){prices.value=prices.value.filter((_,i)=>i!==index)}
watch(()=>[scopes.value,prices.value],()=>{if(scopes.value.length!==1)return;const scope=scopes.value[0];for(const row of prices.value)if((!row.projectType||row.projectType===scope.type)&&(!row.languageKey||row.languageKey===scope.language))bind(row,scope)},{immediate:true})
</script>
<style scoped>
.price-card{border:1px solid #dbe3ed;border-radius:8px;padding:14px;margin:12px 0;background:#fff}
.repeat-title{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.preliminary-price-entry{border-top:1px solid #e2e8f0;padding-top:12px;margin-top:12px}
</style>
