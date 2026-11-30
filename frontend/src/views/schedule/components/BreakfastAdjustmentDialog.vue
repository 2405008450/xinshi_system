<template>
<DraggableFormDialog :model-value="true" title="调整早餐打卡选项" width="min(600px, calc(100vw - 32px))" append-to-body @update:model-value="value=>!value&&emit('close')">
 <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" data-auto-draft="off"><el-form-item label="是否在早餐后打卡" prop="breakfast_after_eating"><el-radio-group v-model="form.breakfast_after_eating"><el-radio :value="true">是</el-radio><el-radio :value="false">否</el-radio></el-radio-group></el-form-item><el-form-item label="调整原因" prop="reason"><el-input v-model="form.reason" type="textarea" :rows="3" maxlength="500"/></el-form-item></AppForm>
 <p>历史记录也可调整。保存后重新计算早餐扣减、违纪次数和周/月统计，保留原值、调整人、时间及原因。</p>
 <template #footer><el-button :disabled="saving" @click="emit('close')">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存调整</el-button></template>
</DraggableFormDialog>
</template>
<script setup>
import {reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {chatClientType} from '@/utils/chatDevice'
const props=defineProps({record:{type:Object,required:true}}),emit=defineEmits(['close','saved'])
const formRef=ref(),saving=ref(false),form=reactive({breakfast_after_eating:props.record.confirmations?.breakfast_after_eating??null,reason:'',revision:props.record.confirmations?.breakfast_revision||0})
const rules={breakfast_after_eating:[{required:true,message:'请选择早餐打卡选项'}],reason:[{required:true,whitespace:true,message:'请填写调整原因'}]}
async function save(){if(saving.value||!await formRef.value.validate().catch(()=>false))return;saving.value=true;try{await api.put(`/attendance/clock/${props.record.id}/breakfast`,form,{headers:{'X-Client-Type':chatClientType(navigator)}});ElMessage.success('已保存调整并重新计算统计');emit('saved');emit('close')}catch(e){ElMessage.error(e.detail||'调整失败，请刷新后重试')}finally{saving.value=false}}
</script>
