<template>
  <section class="consultation-follow-ups">
    <header><strong>跟进记录 · 累计 {{data.total_follow_up_count||0}} 次</strong><el-button v-if="editable" type="primary" :disabled="data.ready===false" @click="open">新增跟进</el-button></header>
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <div v-if="data.legacy&&(data.legacy.count||data.legacy.status||data.legacy.remarks)" class="legacy-follow-up"><strong>历史跟进汇总（{{data.legacy.count||0}}次）</strong><span>{{formatBusinessDateTime(data.legacy.occurred_at)}} · {{data.legacy.status||'-'}}</span><p>{{data.legacy.remarks||'-'}}</p><small>原记录仅保存汇总信息，无法还原的逐次明细不作补造。</small></div>
    <el-table :data="data.items" v-loading="loading" size="small" border><el-table-column label="跟进时间" min-width="170"><template #default="{row}">{{formatBusinessDateTime(row.occurred_at)}}</template></el-table-column><el-table-column prop="person_name" label="跟进人" min-width="110"/><el-table-column prop="status" label="跟进状态" min-width="140"/><el-table-column prop="remarks" label="跟进备注" min-width="260" show-overflow-tooltip/><el-table-column prop="actor_name" label="记录人" min-width="110"/></el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="data.total" layout="total,sizes,prev,pager,next" @current-change="load" @size-change="page=1;load()"/>
    <DraggableFormDialog v-model="visible" title="新增咨询跟进" width="min(760px, calc(100vw - 32px))" top="5vh" class="consultation-follow-up-editor" append-to-body :close-on-click-modal="false" :before-close="done=>{if(!saving)done()}">
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="saving"><el-form-item label="跟进时间" prop="time"><el-date-picker v-model="form.time" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%"/></el-form-item><el-form-item label="跟进人" prop="person_id"><el-select v-model="form.person_id" filterable clearable placeholder="留空为本人"><el-option v-for="person in people" :key="person.id" :value="person.id" :label="person.full_name||person.username"/></el-select></el-form-item><el-form-item label="跟进状态" prop="status"><el-input v-model="form.status" maxlength="20" placeholder="如：已联系，等待客户反馈"/></el-form-item><el-form-item label="跟进备注" prop="remarks"><el-input v-model="form.remarks" type="textarea" :rows="4" maxlength="10000"/></el-form-item></AppForm>
      <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存跟进</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import {onBeforeUnmount,onMounted,reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AppForm from '@/components/common/AppForm.vue'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
const props=defineProps({consultationId:{type:String,required:true},editable:Boolean,people:{type:Array,default:()=>[]}})
const emit=defineEmits(['saved'])
const data=ref({items:[],total:0,ready:true}),page=ref(1),pageSize=ref(10),loading=ref(false),error=ref(''),visible=ref(false),saving=ref(false),formRef=ref()
const form=reactive({time:'',person_id:'',status:'',remarks:''}),rules={time:[{required:true,message:'请选择跟进时间',trigger:'change'}],status:[{required:true,whitespace:true,message:'请填写跟进状态',trigger:'blur'}]}
let controller,sequence=0,requestId,requestSignature
async function load(){controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const result=await api.get(`/consultations/${props.consultationId}/follow-ups`,{params:{page:page.value,page_size:pageSize.value},signal:controller.signal});if(current===sequence)data.value=result}catch(e){if(current===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'跟进记录读取失败'}finally{if(current===sequence)loading.value=false}}
function open(){Object.assign(form,{time:businessDateTimeInputValue(),person_id:'',status:'',remarks:''});requestId=crypto.randomUUID();requestSignature='';visible.value=true}
async function save(){if(saving.value||!await formRef.value?.validate().catch(()=>false))return;saving.value=true;try{const payload={occurred_at:form.time+'+08:00',person_id:form.person_id||null,status:form.status.trim(),remarks:form.remarks.trim()},signature=JSON.stringify(payload);if(requestSignature&&requestSignature!==signature)requestId=crypto.randomUUID();requestSignature=signature;await api.post(`/consultations/${props.consultationId}/follow-ups`,{request_id:requestId,...payload});visible.value=false;page.value=1;await load();emit('saved');ElMessage.success('跟进记录已保存')}catch(e){ElMessage.error(e.detail||'跟进保存失败，请重试')}finally{saving.value=false}}
onMounted(load);onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>.consultation-follow-ups{padding:16px;background:#f8fafc}.consultation-follow-ups>header{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}.legacy-follow-up{padding:10px;border:1px solid #e2e8f0;border-radius:6px;background:white;margin-bottom:12px}.legacy-follow-up>span{margin-left:12px}.legacy-follow-up p{white-space:pre-wrap;overflow-wrap:anywhere}.legacy-follow-up small{color:#64748b}.el-pagination{margin-top:10px;flex-wrap:wrap}.el-select{width:100%}</style>
<style>.consultation-follow-up-editor.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.consultation-follow-up-editor .el-dialog__header,.consultation-follow-up-editor .el-dialog__footer{flex-shrink:0}.consultation-follow-up-editor .el-dialog__body{flex:1;min-height:0;overflow:auto}.consultation-follow-up-editor .el-dialog__footer{background:#f8fafc;border-top:1px solid #e2e8f0}</style>
