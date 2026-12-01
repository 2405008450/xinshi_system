<template>
  <div class="contact-names-editor">
    <section v-for="(row, index) in names" :key="index" class="contact-person-card" data-dialog-field-search-group :data-dialog-field-search-group-title="`客户联系人${index+1}`">
      <div class="contact-person-heading"><strong>客户联系人 {{index+1}}</strong><el-button v-if="names.length>1" link type="danger" :aria-label="`移除联系人${index+1}`" @click="remove(index)">移除</el-button></div>
      <el-row :gutter="16">
        <el-col :xs="24" :md="12"><el-form-item label="联系人" :prop="['contact_people',index,'name']" :rules="nameRules(row)"><el-input :model-value="row.name" maxlength="100" placeholder="请输入联系人姓名" :aria-label="`客户联系人${index+1}`" @update:model-value="value=>update(index,'name',value)" /></el-form-item></el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="职位" :prop="['contact_people', index, 'job_title']">
            <el-input :model-value="row.job_title ?? ''" maxlength="100" placeholder="请输入职位（选填）"
              :aria-label="`联系人${index+1}职位`" @update:model-value="value => update(index, 'job_title', value)" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="部门" :prop="['contact_people', index, 'department']">
            <el-input :model-value="row.department ?? ''" maxlength="100" placeholder="请输入部门（选填）"
              :aria-label="`联系人${index+1}部门`" @update:model-value="value => update(index, 'department', value)" />
          </el-form-item>
        </el-col>
        <el-col v-if="row.company != null" :xs="24" :md="12">
          <el-form-item label="所在公司" :prop="['contact_people', index, 'company']">
            <el-input :model-value="row.company" maxlength="200" placeholder="请输入所在公司（选填）"
              :aria-label="`联系人${index+1}所在公司`" @update:model-value="value => update(index, 'company', value)" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="联系方式" :prop="['contact_people',index,'contact_method']" :rules="contactMethodRules">
            <details v-if="canViewClientContacts" class="contact-methods-disclosure"><summary>展开联系方式{{row.contact_method?'（已填写）':''}}</summary><ClientContactMethods :model-value="row.contact_method"
              :label="`联系人${index+1}联系方式`" @update:model-value="value=>update(index,'contact_method',value)" /></details>
            <ReadonlyField v-else model-value="仅客户部、销售部、行政部可查看" source="locked" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-button v-if="row.company == null" link type="primary" :aria-label="`联系人${index+1}添加所在公司`" @click="update(index,'company','')">添加所在公司</el-button>
      <el-form-item label="说明" :prop="['contact_people',index,'description']"><el-input :model-value="row.description" type="textarea" :rows="2" maxlength="5000" :aria-label="`联系人${index+1}说明`" placeholder="填写联系偏好或其他说明" @update:model-value="value=>update(index,'description',value)" /></el-form-item>
    </section>
    <el-button link type="primary" @click="add">添加客户联系人</el-button>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import ReadonlyField from './ReadonlyField.vue'
import ClientContactMethods from './ClientContactMethods.vue'
import {useClientContactAccess} from '@/composables/useClientContactAccess'
const {canViewClientContacts}=useClientContactAccess()
const props=defineProps({modelValue:{type:Array,default:()=>[]},required:{type:Boolean,default:true}})
const emit=defineEmits(['update:modelValue'])
const contactMethodRules = [{ type: 'string', max: 5000, message: '联系方式合计不能超过 5000 个字符' }]
const nameRules=row=>[
  {required:props.required || names.value.length>1 || Boolean(row.department?.trim() || row.company?.trim() || row.job_title?.trim() || row.contact_method?.trim() || row.description?.trim()),whitespace:true,message:'请填写联系人姓名',trigger:['blur','change']},
  {validator:(_rule,value,done)=>{const key=String(value||'').trim().toLowerCase();done(key&&names.value.filter(item=>String(item.name||'').trim().toLowerCase()===key).length>1?new Error('联系人姓名不能重复'):undefined)},trigger:['blur','change']},
]
const blank=()=>({name:'',contact_method:'',description:''})
const names=computed(()=>props.modelValue.length?props.modelValue:[blank()])
function update(index,key,value){const next=names.value.map(row=>({...row}));next[index][key]=value;emit('update:modelValue',next)}
function add(){emit('update:modelValue',[...names.value.map(row=>({...row})),blank()])}
function remove(index){emit('update:modelValue',names.value.filter((_,item)=>item!==index))}
</script>
<style scoped>.contact-names-editor{width:100%;display:grid;gap:12px}.contact-person-card{padding:14px 16px 0;border:1px solid var(--el-border-color-lighter);border-radius:8px;min-width:0}.contact-person-heading{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px}.contact-names-editor>.el-button{justify-self:start}.contact-person-card :deep(.el-form-item__label){white-space:nowrap}</style>
