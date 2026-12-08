<template><details :open="initialOpen" class="candidate-salary" @toggle="loadWhenOpen"><summary>月薪／年薪</summary><div v-loading="loading"><el-alert v-if="error" :title="error" type="error" :closable="false"/><AppForm :model="form" label-position="top" :disabled="!canWrite||saving"><el-form-item label="月薪"><el-input-number v-model="form.monthly_salary" :min="0" :precision="2" :controls="false" placeholder="填写月薪"/></el-form-item><el-form-item label="年薪"><el-input-number v-model="form.annual_salary" :min="0" :precision="2" :controls="false" placeholder="填写年薪"/></el-form-item><el-form-item label="货币"><el-select v-model="form.currency"><el-option v-for="code in ['CNY','USD','EUR','HKD','GBP','JPY']" :key="code" :value="code"/></el-select></el-form-item></AppForm><small v-if="updatedAt">更新于 {{formatBusinessDateTimeMinute(updatedAt)}}</small><el-button v-if="canWrite" type="primary" :loading="saving" :disabled="loading||!loaded" @click="save">保存薪资</el-button><el-button v-if="error" @click="load">重新加载</el-button></div></details></template>
<script setup>
import {reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
const props=defineProps({candidateId:{type:String,required:true},canWrite:Boolean,initialOpen:Boolean}),form=reactive({monthly_salary:undefined,annual_salary:undefined,currency:'CNY'}),loading=ref(false),saving=ref(false),loaded=ref(false),error=ref(''),updatedAt=ref('');let revision=0
const emit=defineEmits(['saved'])
function apply(data){Object.assign(form,{monthly_salary:data.monthly_salary==null?undefined:Number(data.monthly_salary),annual_salary:data.annual_salary==null?undefined:Number(data.annual_salary),currency:data.currency});revision=data.revision;updatedAt.value=data.updated_at;loaded.value=true}
async function load(){loading.value=true;error.value='';try{apply(await api.get(`/projects/recruitment/candidates/${props.candidateId}/salary`))}catch(e){error.value=e.detail||'薪资读取失败'}finally{loading.value=false}}
function loadWhenOpen(event){if(event.target.open&&!loaded.value)void load()}
async function save(){saving.value=true;try{apply(await api.put(`/projects/recruitment/candidates/${props.candidateId}/salary`,{revision,...form,monthly_salary:form.monthly_salary??null,annual_salary:form.annual_salary??null}));error.value='';emit('saved');ElMessage.success('薪资已保存')}catch(e){error.value=e.detail||'薪资保存失败'}finally{saving.value=false}}
</script>
<style scoped>summary{cursor:pointer;font-weight:600;margin:12px 0}.candidate-salary{min-width:180px}.el-input-number,.el-select{width:100%}small{display:block;color:#64748b;margin-bottom:8px}</style>
