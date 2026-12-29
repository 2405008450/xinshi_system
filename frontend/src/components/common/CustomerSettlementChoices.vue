<template>
  <el-form-item v-for="field in fields" :key="field.key" :label="field.label" class="settlement-choice">
    <div class="choice-row">
      <BillingTaxModeSelect v-if="field.key==='tax_mode'" :model-value="settings.tax_mode"
        :disabled="disabled" :aria-label="prefix+field.label" @change="emit('save',field.key,$event)" />
      <el-select v-else :model-value="settings[field.key] ?? 'unset'" :disabled="disabled"
        :aria-label="prefix+field.label" @change="emit('save',field.key,$event==='unset'?null:$event)">
        <el-option label="未填写" value="unset" />
        <el-option v-for="[value,label] in field.options" :key="String(value)" :value="value" :label="label" />
      </el-select>
      <slot v-if="field.kind" name="document-action" :kind="field.kind" />
    </div>
    <el-input v-model="draft[field.key]" size="small" placeholder="说明" :disabled="disabled" clearable
      :aria-label="prefix+field.label+'说明'" :data-dialog-field-search-label="prefix+field.label+'说明'"
      :maxlength="2000" @change="saveNote(field,$event)" />
    <small>{{ sourceText(field.key) }}</small>
  </el-form-item>
</template>

<script setup>
import {computed,reactive,watch} from 'vue'
import {translationSettlementModeLabels} from '@/utils/settlementModes'
import {financeSubjectLabels} from '@/utils/financeSubjects'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
import BillingTaxModeSelect from './BillingTaxModeSelect.vue'

const props=defineProps({settings:{type:Object,required:true},disabled:Boolean,includeInvoiceSubject:Boolean,prefix:{type:String,default:''}})
const emit=defineEmits(['save'])
const requirements=[[true,'需'],[false,'无需']]
const subjects=Object.entries(financeSubjectLabels)
const fields=computed(()=>[
  {key:'payment_method',label:'结算模式',options:Object.entries(translationSettlementModeLabels)},
  {key:'statement_subject_key',label:'对账单主体',options:subjects},
  ...(props.includeInvoiceSubject ? [{key:'invoice_subject_key',label:'发票主体',options:subjects}] : []),
  {key:'quotation_required',kind:'quotation',label:'是否需报价单',options:requirements},
  {key:'statement_required',kind:'statement',label:'是否需对账单',options:requirements},
  {key:'invoice_required',kind:'invoice',label:'是否需发票',options:requirements},
  {key:'tax_mode',label:'计费口径'},
])
function note({kind,key}){
  return (kind ? props.settings.document_notes?.[kind] : props.settings.preference_notes?.[key]) || ''
}
const draft=reactive({})
watch([()=>props.settings,fields],()=>{
  for (const field of fields.value) draft[field.key]=note(field)
},{immediate:true})
function saveNote(field,value){
  if (note(field)===value) return
  const name=field.kind ? 'document_notes' : 'preference_notes'
  emit('save',name,{[field.kind||field.key]:value})
}
function sourceText(key){
  const source=props.settings.choice_sources?.[key]
  if (source?.kind==='linked') return key==='invoice_subject_key' ? '自动带入对账单主体' : '自动带入发票主体'
  if (source?.kind==='manual') {
    return ['人工调整',source.actor_name,source.at && formatBusinessDateTimeMinute(source.at)].filter(Boolean).join(' · ')
  }
  if (source?.kind==='project') {
    const origin=source.tie ? '并列，取最近项目' : '项目同步'
    const type=({translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'})[source.module]
    return [origin,`${source.count}/${source.total} 个项目`,[type,source.order_no].filter(Boolean).join(' ')].join(' · ')
  }
  if (source?.kind==='legacy') return `沿用${source.label}设置`
  if (source?.kind==='conflict') return `${source.labels.join('、')}原设置不同，请确认`
  return props.settings[key]==null ? '暂无项目选定此项' : '已有设置，未记录来源'
}
</script>

<style scoped>
.settlement-choice { min-width:0; margin-bottom:0; }
.choice-row { display:flex; align-items:center; flex-wrap:wrap; gap:4px; width:100%; margin-bottom:6px; }
.choice-row .el-select { flex:1 1 110px; min-width:0; }
.settlement-choice small { width:100%; margin-top:5px; font-size:12px; line-height:1.5; color:var(--el-text-color-secondary); overflow-wrap:anywhere; }
</style>
