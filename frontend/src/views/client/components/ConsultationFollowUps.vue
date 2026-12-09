<template><section class="consultation-follow-ups">
 <header><strong>跟进记录 · 累计 {{data.total_follow_up_count||0}} 次</strong><div v-if="editable"><el-button :disabled="saving||data.ready===false" @click="add()">新增一行</el-button><el-input-number v-model="addCount" :min="1" :max="100" :precision="0" :controls="false" aria-label="新增跟进行数"/><el-button :disabled="saving||data.ready===false" @click="add(addCount)">新增多行</el-button></div></header>
 <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
 <div v-if="data.legacy&&(data.legacy.count||data.legacy.status||data.legacy.remarks)" class="legacy-follow-up"><strong>历史跟进汇总（{{data.legacy.count||0}}次）</strong><span>{{formatBusinessDateTime(data.legacy.occurred_at)}} · {{data.legacy.status||'-'}}</span><p>{{data.legacy.remarks||'-'}}</p><small>原记录仅保存汇总信息，无法还原的逐次明细不作补造。</small></div>
 <AppForm ref="formRef" :model="form" :disabled="saving"><el-table :data="tableRows" v-loading="loading" size="small" border row-key="key">
  <el-table-column label="跟进时间" min-width="200"><template #default="{row}"><el-form-item v-if="row.draft" :prop="['rows',draftIndex(row),'time']" :rules="[{validator:(_rule,value,done)=>done(meaningful(row)&&!value?new Error('请选择跟进时间'):undefined)}]"><el-date-picker v-model="row.time" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" aria-label="跟进时间"/></el-form-item><span v-else>{{formatBusinessDateTime(row.occurred_at)}}</span></template></el-table-column>
  <el-table-column label="跟进人" min-width="140"><template #default="{row}"><el-select v-if="row.draft" v-model="row.person_id" filterable clearable placeholder="留空为本人" aria-label="跟进人"><el-option v-for="person in people" :key="person.id" :value="person.id" :label="person.full_name||person.username"/></el-select><span v-else>{{row.person_name}}</span></template></el-table-column>
  <el-table-column label="跟进状态" min-width="175"><template #default="{row}"><el-form-item v-if="row.draft" :prop="['rows',draftIndex(row),'status']" :rules="[{validator:(_rule,value,done)=>done(meaningful(row)&&!value?.trim()?new Error('请填写跟进状态'):undefined)}]"><el-input v-model="row.status" maxlength="20" placeholder="填写跟进状态" aria-label="跟进状态"/></el-form-item><span v-else>{{row.status}}</span></template></el-table-column>
  <el-table-column label="跟进备注" min-width="280"><template #default="{row}"><el-input v-if="row.draft" v-model="row.remarks" type="textarea" :autosize="{minRows:2,maxRows:6}" maxlength="10000" placeholder="直接填写跟进备注" aria-label="跟进备注"/><span v-else class="follow-up-note">{{row.remarks}}</span></template></el-table-column>
  <el-table-column label="记录人" min-width="130"><template #default="{row}"><span>{{row.draft?'保存时自动记录本人':row.actor_name}}</span><small v-if="!row.draft">{{formatBusinessDateTime(row.created_at)}}</small></template></el-table-column>
  <el-table-column v-if="editable" label="操作" width="80"><template #default="{row}"><el-button v-if="row.draft" link type="danger" @click="remove(row)">移除行</el-button></template></el-table-column>
 </el-table></AppForm>
 <footer v-if="editable"><span>跟进时间默认当前时间，可补录；跟进人留空为本人。空白行不保存。</span><el-button type="primary" :loading="saving" :disabled="data.ready===false" @click="save">保存跟进</el-button></footer>
 <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="data.total" layout="total,sizes,prev,pager,next" @current-change="load" @size-change="page=1;load()"/>
</section></template>
<script setup>
import { createUuid } from '@/utils/uuid'
import {computed,onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import AppForm from '@/components/common/AppForm.vue'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
const props=defineProps({consultationId:{type:String,required:true},editable:Boolean,people:{type:Array,default:()=>[]}}),emit=defineEmits(['saved'])
const data=ref({items:[],total:0,ready:true}),page=ref(1),pageSize=ref(10),addCount=ref(5),loading=ref(false),error=ref(''),saving=ref(false),formRef=ref(),form=reactive({rows:[]})
const newRow=()=>({draft:true,key:createUuid(),requestId:createUuid(),time:businessDateTimeInputValue(),person_id:'',status:'',remarks:''})
if(props.editable)form.rows.push(newRow())
const tableRows=computed(()=>[...(data.value.items||[]).map(row=>({...row,key:row.id})),...(props.editable?form.rows:[])])
const draftIndex=row=>form.rows.findIndex(item=>item.key===row.key)
const meaningful=row=>!!(row.status?.trim()||row.remarks?.trim()||row.person_id)
function add(count=1){if(form.rows.length+count>100)return ElMessage.warning('最多同时填写100行');form.rows.push(...Array.from({length:count},newRow))}
function remove(row){form.rows.splice(draftIndex(row),1);if(!form.rows.length)add()}
let controller,sequence=0
async function load(){controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const result=await api.get(`/consultations/${props.consultationId}/follow-ups`,{params:{page:page.value,page_size:pageSize.value},signal:controller.signal});if(current===sequence)data.value=result}catch(e){if(current===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'跟进记录读取失败'}finally{if(current===sequence)loading.value=false}}
async function save(){if(saving.value||!await formRef.value.validate().catch(()=>false))return;const rows=form.rows.filter(meaningful);if(!rows.length)return ElMessage.info('请先填写跟进状态或备注');saving.value=true;try{const items=rows.map(row=>{const value={occurred_at:row.time+'+08:00',person_id:row.person_id||null,status:row.status.trim(),remarks:row.remarks.trim()},signature=JSON.stringify(value);if(row.signature&&row.signature!==signature)row.requestId=createUuid();row.signature=signature;return {request_id:row.requestId,...value}});await api.post(`/consultations/${props.consultationId}/follow-ups/batch`,{items});form.rows=[newRow()];page.value=1;await load();emit('saved');ElMessage.success('跟进记录已保存')}catch(e){ElMessage.error(e.detail||'跟进保存失败，请重试')}finally{saving.value=false}}
onMounted(load);onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>.consultation-follow-ups{padding:16px;background:#f8fafc}.consultation-follow-ups>header,.consultation-follow-ups>footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px}.consultation-follow-ups>header>div{display:flex;align-items:center;gap:8px}.consultation-follow-ups>header .el-input-number{width:80px}.consultation-follow-ups>footer{margin:12px 0;font-size:12px;color:#64748b}.consultation-follow-ups :deep(.el-form-item){margin:0}.consultation-follow-ups :deep(.el-form-item__content){margin:0!important;min-width:0}.consultation-follow-ups :deep(.el-date-editor),.el-select{width:100%}.follow-up-note,.legacy-follow-up p{white-space:pre-wrap;overflow-wrap:anywhere}small{display:block;color:#64748b}.legacy-follow-up{padding:10px;background:white;border:1px solid #e2e8f0;margin-bottom:10px}</style>
