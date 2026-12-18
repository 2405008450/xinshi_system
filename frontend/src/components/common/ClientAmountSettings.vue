<template>
  <details class="client-amount-settings" data-auto-draft="off">
    <summary><strong>小数位数设置</strong></summary>
    <p>为客户指定的位数适用于四类项目，财务表、对账单和各财务窗口同步显示。未指定的字段按「财务管理 → 财务设置 → 金额设置」中对应项目类型的位数显示。</p>
    <div class="client-amount-grid">
      <div v-for="(label,kind) in financeAmountKinds" :key="kind" :data-dialog-field-search-label="label+'小数位数'" data-dialog-field-search-aliases="小数点设置">
        <span>{{ label }}小数位数</span>
        <el-select :model-value="selection(kind)" :aria-label="label+'小数位数'" @change="change(kind,$event)">
          <el-option value="general" label="跟随财务通用设置" />
          <el-option v-for="n in 7" :key="n" :label="(n-1)+'位'" :value="n-1" />
        </el-select>
        <small>{{ preview(kind) }}</small>
      </div>
    </div>
    <div class="client-amount-note">
      <span>修改后自动保存在当前账号的本浏览器中。仅显示时四舍五入，原始金额和计算结果不变。</span>
      <el-button link type="primary" :disabled="!hasOverrides" @click="restore">全部跟随财务通用设置</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
  </details>
</template>

<script setup>
import {computed,ref,watch} from 'vue'
import {
  financeAmountKinds, financeAmountModules, financeAmountDigits, formatAmountDecimals,
  readClientAmountSettings, saveClientAmountSettings,
} from '@/utils/financeAmountDisplay'

const props=defineProps({clientId:{type:[Number,String],required:true}})
const settings=computed(()=>readClientAmountSettings(props.clientId))
const hasOverrides=computed(()=>Object.keys(financeAmountKinds).some(kind=>selection(kind)!=='general'))
const error=ref('')
watch(()=>props.clientId,()=>{error.value=''})
function selection(kind){
  return settings.value.digits[kind]??'general'
}
function preview(kind){
  const groups=new Map()
  for(const [module,label] of Object.entries(financeAmountModules)){
    const digits=financeAmountDigits(module,kind,props.clientId)
    if(!groups.has(digits))groups.set(digits,[])
    groups.get(digits).push(label)
  }
  if(groups.size===1)return '显示示例　'+formatAmountDecimals('123.456789',groups.keys().next().value)
  return [...groups].map(([digits,labels])=>labels.join('、')+' '+digits+' 位').join('　')
}
function save(changes){
  try{
    saveClientAmountSettings(props.clientId,changes)
    error.value=''
  }catch{
    error.value='小数位数未保存，请检查浏览器存储权限后重试。'
  }
}
function change(kind,value){save({[kind]:value==='general'?null:value})}
function restore(){save(Object.fromEntries(Object.keys(financeAmountKinds).map(kind=>[kind,null])))}
</script>

<style scoped>
.client-amount-settings p,.client-amount-note,.client-amount-grid small{color:var(--el-text-color-secondary);font-size:13px;line-height:1.6}
.client-amount-settings p{margin:0 0 12px}
.client-amount-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:12px 18px}
.client-amount-grid>div{display:grid;gap:6px;min-width:0}
.client-amount-grid .el-select{width:100%}
.client-amount-note{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-top:12px}
</style>
