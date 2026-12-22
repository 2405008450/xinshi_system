<template>
  <details class="contact-names-editor" role="region" :aria-label="entityLabel+'联系人'" data-dialog-field-search-group :data-dialog-field-search-group-title="entityLabel+'联系人'">
    <summary class="contacts-region-summary"><strong>{{entityLabel}}联系人</strong></summary>
    <p v-if="unverifiedName" class="el-text el-text--warning">
      历史姓名「{{ unverifiedName }}」身份待核实。确认是{{entityLabel}}联系人后，请在下方填写。客户经理请在项目中登记。
    </p>
    <header class="contacts-region-heading">
      <el-button link type="primary" @click="add">添加{{entityLabel}}联系人</el-button>
    </header>
    <section v-for="(row, index) in names" :key="index" class="contact-person-card"
      data-dialog-field-search-group :data-dialog-field-search-group-title="`${entityLabel}联系人${index+1}`">
      <div class="contact-person-heading">
        <strong>联系人 {{ index+1 }}</strong>
        <div class="contact-person-actions">
          <el-button v-if="row.company == null" link type="primary"
            :aria-label="`联系人${index+1}添加所在公司`" @click="update(index,'company','')">添加所在公司</el-button>
          <el-button v-if="names.length>1" link type="danger" :aria-label="`移除联系人${index+1}`" @click="remove(index)">移除</el-button>
        </div>
      </div>
      <div class="contact-person-fields">
        <el-form-item label="联系人" :prop="['contact_people',index,'name']" :rules="nameRules(row)">
          <el-input :model-value="row.name" maxlength="100" placeholder="请输入联系人姓名"
            :aria-label="`${entityLabel}联系人${index+1}`" @update:model-value="value=>update(index,'name',value)" />
        </el-form-item>
        <el-form-item label="职位" :prop="['contact_people',index,'job_title']">
          <el-input :model-value="row.job_title ?? ''" maxlength="100" placeholder="职位（选填）"
            :aria-label="`联系人${index+1}职位`" @update:model-value="value=>update(index,'job_title',value)" />
        </el-form-item>
        <el-form-item label="部门" :prop="['contact_people',index,'department']">
          <el-input :model-value="row.department ?? ''" maxlength="100" placeholder="部门（选填）"
            :aria-label="`联系人${index+1}部门`" @update:model-value="value=>update(index,'department',value)" />
        </el-form-item>
        <el-form-item v-if="row.company != null" label="所在公司" :prop="['contact_people',index,'company']"
          class="contact-company-field">
          <el-input :model-value="row.company" maxlength="200" placeholder="所在公司（选填）"
            :aria-label="`联系人${index+1}所在公司`" @update:model-value="value=>update(index,'company',value)" />
        </el-form-item>
        <el-form-item label="联系方式" :prop="['contact_people',index,'contact_method']" :rules="contactMethodRules">
          <details v-if="canViewClientContacts" class="contact-methods-disclosure">
            <summary>展开联系方式{{row.contact_method?'（已填写）':''}}</summary>
            <ClientContactMethods :model-value="row.contact_method" :label="`联系人${index+1}联系方式`"
              @update:model-value="value=>update(index,'contact_method',value)" />
          </details>
          <ReadonlyField v-else model-value="仅客户部、销售部、行政与财务部可查看" source="locked" />
        </el-form-item>
        <el-form-item label="所在微信（即公司手机）" :prop="['contact_people',index,'company_wechat']" class="contact-company-wechat-field">
          <el-input v-if="canViewClientContacts" :model-value="row.company_wechat ?? ''" maxlength="200" placeholder="填写公司手机或微信账号（选填）"
            :aria-label="`联系人${index+1}所在微信（即公司手机）`" @update:model-value="value=>update(index,'company_wechat',value)" />
          <ReadonlyField v-else model-value="仅客户部、销售部、行政与财务部可查看" source="locked" />
        </el-form-item>
        <el-form-item label="说明" :prop="['contact_people',index,'description']" class="contact-description-field">
          <el-input :model-value="row.description" type="textarea" :autosize="{minRows:1,maxRows:3}" maxlength="5000"
            :aria-label="`联系人${index+1}说明`" placeholder="填写联系偏好或其他说明"
            @update:model-value="value=>update(index,'description',value)" />
        </el-form-item>
      </div>
    </section>
  </details>
</template>
<script setup>
import { computed } from 'vue'
import ReadonlyField from './ReadonlyField.vue'
import ClientContactMethods from './ClientContactMethods.vue'
import {useClientContactAccess} from '@/composables/useClientContactAccess'
const {canViewClientContacts}=useClientContactAccess()
const props=defineProps({modelValue:{type:Array,default:()=>[]},required:{type:Boolean,default:true},entityLabel:{type:String,default:'客户'},unverifiedName:String})
const emit=defineEmits(['update:modelValue'])
const contactMethodRules = [{ type: 'string', max: 5000, message: '联系方式合计不能超过 5000 个字符' }]
const nameRules=row=>[
  {required:props.required || names.value.length>1,whitespace:true,message:'请填写联系人姓名',trigger:['blur','change']},
  {validator:(_rule,value,done)=>{const key=String(value||'').trim().toLowerCase();done(key&&names.value.filter(item=>String(item.name||'').trim().toLowerCase()===key).length>1?new Error('联系人姓名不能重复'):undefined)},trigger:['blur','change']},
]
const blank=()=>({name:'',contact_method:'',description:''})
const names=computed(()=>props.modelValue.length?props.modelValue:[blank()])
function update(index,key,value){const next=names.value.map(row=>({...row}));next[index][key]=value;emit('update:modelValue',next)}
function add(){emit('update:modelValue',[...names.value.map(row=>({...row})),blank()])}
function remove(index){emit('update:modelValue',names.value.filter((_,item)=>item!==index))}
</script>
<style scoped>
.contact-names-editor {
  width: 100%;
  min-width: 0;
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
  padding: 12px 14px;
  box-sizing: border-box;
}
.contacts-region-heading,.contact-person-heading,.contact-person-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.contacts-region-summary { cursor: pointer; }
.contacts-region-heading { padding: 8px 0; justify-content: flex-end; }
.contact-person-card {
  padding: 10px 0 0;
  border-top: 1px solid var(--el-border-color-lighter);
  min-width: 0;
}
.contact-person-heading { margin-bottom: 8px; }
.contact-person-heading strong { font-size: 14px; }
.contact-person-actions { justify-content: flex-end; flex-wrap: wrap; }
.contact-person-fields {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) repeat(2, minmax(0, 1fr));
  gap: 0 16px;
  align-items: start;
}
.contact-person-fields :deep(.el-form-item) { min-width: 0; margin-bottom: 12px; }
.contact-person-fields :deep(.el-form-item__label) {
  width: 76px !important;
  white-space: nowrap;
  flex-shrink: 0;
}
.contact-person-fields :deep(.el-form-item__content) { min-width: 0; }
.contact-description-field { grid-column: span 2; }
.contact-company-wechat-field { grid-column: span 2; }
.contact-company-wechat-field :deep(.el-form-item__label){width:190px !important}
.contact-company-field { grid-column: 1 / -1; }
.contact-methods-disclosure { width: 100%; min-width: 0; }
.contact-methods-disclosure summary { cursor: pointer; }
@media (max-width: 900px) {
  .contact-person-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .contact-description-field { grid-column: 1 / -1; }
}
@media (max-width: 560px) {
  .contact-person-fields { grid-template-columns: minmax(0, 1fr); }
  .contact-description-field { grid-column: auto; }
  .contact-company-wechat-field { grid-column: auto; }
  .contact-names-editor { padding: 10px; }
}
</style>
