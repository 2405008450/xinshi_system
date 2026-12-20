<template>
  <DraggableFormDialog v-model="visible" :title="request?'付款请求':'付款详情'" append-to-body destroy-on-close width="min(640px, calc(100vw - 32px))" top="5vh" class="dispatch-payment-dialog" :close-on-click-modal="false">
    <AppForm ref="editor" :model="form" label-position="top" data-auto-draft="off">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="订单号">{{row.order_no}}</el-descriptions-item>
        <el-descriptions-item label="项目名称">{{row.project_name}}</el-descriptions-item>
        <el-descriptions-item label="人选">{{row.candidate_name}}</el-descriptions-item>
        <el-descriptions-item label="付款金额">{{row.month}} 月薪（含加班费）　{{row.currency}} {{row.amount}}</el-descriptions-item>
        <template v-if="!request">
          <el-descriptions-item label="请求人">{{row.requester}}</el-descriptions-item>
          <el-descriptions-item label="付款期限">{{row.due}}</el-descriptions-item>
          <el-descriptions-item label="付款状态">{{row.paid?'已付':'未付'}}</el-descriptions-item>
          <el-descriptions-item label="付款人">{{row.payer||'-'}}</el-descriptions-item>
          <el-descriptions-item label="付款日期">{{formatBusinessDateTimeMinute(row.paid_at)}}</el-descriptions-item>
        </template>
      </el-descriptions>
      <el-form-item v-if="request" label="付款期限" prop="due" :rules="[{required:true,message:'请选择付款期限'}]">
        <el-date-picker v-model="form.due" type="date" value-format="YYYY-MM-DD"/>
      </el-form-item>
      <template v-else-if="manage">
        <el-form-item label="付款状态"><el-select v-model="form.paid"><el-option label="未付" :value="false"/><el-option label="已付" :value="true"/></el-select></el-form-item>
        <el-form-item label="付款截图"><ScreenshotInput v-model="form.proof" type="textarea" images-only @uploading-change="uploading=$event" placeholder="粘贴或上传付款截图"/></el-form-item>
      </template>
      <el-form-item v-else label="付款截图"><ScreenshotText v-if="row.proof" :text="row.proof"/><span v-else>暂无截图</span></el-form-item>
    </AppForm>
    <template #footer><el-button @click="visible=false">关闭</el-button><el-button v-if="manage||request" type="primary" :loading="busy" :disabled="uploading" @click="submit">{{request?'提交付款请求':'保存付款状态'}}</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {ref,reactive} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ScreenshotInput from '@/components/common/ScreenshotInput.vue'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import {formatBusinessDateTimeMinute} from '@/utils/dateTime'
const visible=defineModel(Boolean)
const props=defineProps({row:Object,manage:Boolean,request:Boolean})
const emit=defineEmits(['saved'])
const busy=ref(false),uploading=ref(false),editor=ref()
const form=reactive({due:'',paid:props.row.paid,proof:props.row.proof||''})
async function submit(){
  if(busy.value||!await editor.value.validate().catch(()=>false))return
  busy.value=true
  const {id,revision,amount}=props.row
  try{
    const result=props.request?await api.post('/projects/recruitment/candidates/'+id+'/payment-request',{revision,amount,due:form.due})
      :await api.put('/projects/recruitment/dispatch-payments/'+id,{revision,paid:form.paid,proof:form.proof})
    emit('saved',result)
    visible.value=false
    ElMessage.success(props.request?'付款请求已提交':'付款状态已保存')
  }catch(e){ElMessage.error(e.detail||'付款信息保存失败')}finally{busy.value=false}
}
</script>
<style>
.dispatch-payment-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.dispatch-payment-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.dispatch-payment-dialog>.el-dialog__header,.dispatch-payment-dialog>.el-dialog__footer{flex:none}
.dispatch-payment-dialog .el-descriptions{margin-bottom:16px}
</style>
