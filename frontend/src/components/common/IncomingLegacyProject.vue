<template>
  <div>
    <el-popover title="新系统以前的项目" ref="popup" trigger="click" placement="left" :width="420" popper-style="max-width:calc(100vw - 32px)">
      <template #reference><el-button link type="primary">新系统以前的项目</el-button></template>
      <strong>{{row.payer}} · {{row.currency||'CNY'}} {{row.amount}}</strong>
      <p>请确认已在原财务总表（Excel）核实并登记。提交后将结束本笔核对，新系统不会重复入账。</p>
      <AppForm ref="form" :model="draft" :rules="rules" label-position="top" data-auto-draft="off" :saved-sync-enabled="false" @submit.prevent>
        <el-form-item label="项目款所属年月" prop="month">
          <el-date-picker v-model="draft.month" type="month" format="YYYY年M月的项目款" value-format="YYYY-MM"
            :teleported="false" placeholder="请选择项目款所属年月" :disabled="saving"/>
        </el-form-item>
        <el-form-item label="核实说明" prop="text">
          <el-input v-model="draft.text" type="textarea" :rows="3" maxlength="1000" show-word-limit
            placeholder="请填写项目名称、原表登记位置及核实依据" :disabled="saving"/>
        </el-form-item>
        <el-button type="primary" :loading="saving" @click="submit">已在原表登记，确认提交</el-button>
      </AppForm>
    </el-popover>
  </div>
</template>
<script setup>
import {reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'

const props=defineProps({row:{type:Object,required:true}})
const emit=defineEmits(['saved','refresh'])
const form=ref(),popup=ref(),saving=ref(false)
const draft=reactive({text:'',month:''})
const rules={month:[{required:true,message:'请选择项目款所属年月',trigger:'change'}],
  text:[{required:true,whitespace:true,message:'请填写核实说明',trigger:'blur'}]}
async function submit(){
  if(saving.value||!await form.value.validate().catch(()=>false))return
  saving.value=true
  const row=props.row
  try{
    await api.post(['/incoming-assignments',row.receipt,row.image,row.line,'legacy'].join('/'),
      {text:draft.text.trim(),project_month:draft.month,fingerprint:row.fingerprint},{params:{manager_id:row.manager_id},retry:false})
    popup.value?.hide()
    ElMessage.success('已记录为新系统以前的项目')
    emit('saved')
  }catch(e){
    ElMessage.error(getLocalizedErrorMessage(e,'提交失败'))
    if([403,409].includes(e.response?.status??e.status))emit('refresh')
  }finally{saving.value=false}
}
</script>
