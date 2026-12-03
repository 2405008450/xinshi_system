<template>
  <el-button size="small" :disabled="disabled" @click="open">调整项目日期</el-button>
  <DraggableFormDialog v-model="visible" title="调整项目日期" width="min(920px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false">
    <el-alert type="info" :closable="false" title="项目日期决定订单号中的日期。填写原因后确认调整；已有项目立即保存调整，新增项目的记录随项目保存正式入库。" />
    <AppForm ref="formRef" :model="draft" :rules="rules" label-width="110px" data-auto-draft="off" class="project-date-form">
      <el-form-item label="当前订单号"><ReadonlyField :model-value="model.orderNo || '等待系统取号'" source="auto" /></el-form-item>
      <el-form-item label="当前项目日期"><ReadonlyField :model-value="currentDate || '原编号未包含可识别日期'" source="auto" /></el-form-item>
      <el-form-item label="调整为" prop="date"><el-date-picker v-model="draft.date" type="date" value-format="YYYY-MM-DD" :clearable="false" :disabled-date="invalidDate" aria-label="调整后的项目日期" /></el-form-item>
      <el-form-item label="调整原因" prop="reason"><el-input v-model="draft.reason" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="请说明为什么调整项目日期" /></el-form-item>
      <el-form-item label="操作人"><ReadonlyField :model-value="actor" source="auto" /></el-form-item>
      <el-form-item label="操作时间"><span>确认时自动记录（UTC+8）</span></el-form-item>
    </AppForm>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <h3>项目日期调整记录</h3>
    <el-table :data="records" v-loading="loading" border max-height="300" empty-text="暂无项目日期调整记录">
      <el-table-column prop="from_date" label="调整前日期" width="120" /><el-table-column prop="to_date" label="调整后日期" width="120" />
      <el-table-column prop="reason" label="调整原因" min-width="180" show-overflow-tooltip />
      <el-table-column prop="actor_name" label="操作人" width="100" />
      <el-table-column label="操作时间" min-width="175"><template #default="{row}">{{ formatBusinessDateTime(row.occurred_at) }}{{ row.pending ? '（待项目保存）' : '' }}</template></el-table-column>
      <el-table-column label="订单号" min-width="180"><template #default="{row}"><div v-if="row.previous_order_no">原：{{row.previous_order_no}}</div><div>{{row.order_no}}</div></template></el-table-column>
    </el-table>
    <template #footer><el-button @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="!canAdjust || loading" @click="submit">确认调整</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import api from '@/api'
import ReadonlyField from './ReadonlyField.vue'
import { businessDateTimeInputValue, formatBusinessDateTime } from '@/utils/dateTime'
import { registerProjectDateDraft } from '@/utils/projectDateDrafts'
import { hasPermission } from '@/utils/permission'
import { acknowledgeUnsavedModel } from '@/utils/windowUnsavedState'
const props=defineProps({kind:{type:String,required:true},model:{type:Object,required:true},disabled:Boolean})
const emit=defineEmits(['adjusted'])
onBeforeUnmount(registerProjectDateDraft(props.kind,props.model))
const visible=ref(false),saving=ref(false),loading=ref(false),error=ref(''),history=ref([]),formRef=ref()
const draft=reactive({date:'',reason:''})
const actor=computed(()=>localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前账号')
const canAdjust=computed(()=>!props.disabled && !props.model.parentProjectId && (!props.model.id || props.kind!=='annotation' || hasPermission('projects:order_no:write')))
function numberDate(number){const m=String(number||'').match(/^(?:TP|IP|AP|HP)-(\d{6}|\d{8})-\d+/);if(!m)return '';const v=m[1];return v.length===8?`${v.slice(0,4)}-${v.slice(4,6)}-${v.slice(6)}`:`20${v.slice(0,2)}-${v.slice(2,4)}-${v.slice(4)}`}
const currentDate=computed(()=>props.model.id?numberDate(props.model.orderNo):props.model.projectDate||numberDate(props.model.orderNo)||businessDateTimeInputValue().slice(0,10))
const records=computed(()=>props.model.id?history.value:[...(props.model.projectDateAdjustments||[])].reverse())
watch(()=>props.model.orderNo,number=>{const items=props.model.projectDateAdjustments;if(!props.model.id&&items?.length&&numberDate(number)===items.at(-1).to_date)items.at(-1).order_no=number})
const rules={date:[{required:true,message:'请选择调整后的项目日期',trigger:'change'}],reason:[{required:true,whitespace:true,message:'请填写调整原因',trigger:'blur'}]}
const invalidDate=value=>{const year=value.getFullYear();return year<2000||year>2099}
let sequence=0
async function refresh(){const current=++sequence;loading.value=true;error.value='';try{const result=await api.get(`/business-numbers/project-date/${props.kind}/${props.model.id}/history`);if(current===sequence)history.value=result.items||[]}catch(e){if(current===sequence)error.value=e.detail||e.message||'调整记录加载失败'}finally{if(current===sequence)loading.value=false}}
async function open(){draft.date=currentDate.value;draft.reason='';visible.value=true;error.value='';history.value=[];await nextTick();formRef.value?.clearValidate();if(props.model.id)await refresh();if(!canAdjust.value)error.value=props.model.parentProjectId?'子订单日期跟随母订单，请在母订单窗口调整':'当前账号没有调整订单号的权限'}
async function submit(){
  if(saving.value||!canAdjust.value||!await formRef.value?.validate().catch(()=>false))return
  if(draft.date===currentDate.value){error.value='调整后的项目日期与当前日期相同';return}
  saving.value=true;error.value=''
  try{
    if(props.model.id){
      const result=await api.post(`/business-numbers/project-date/${props.kind}/${props.model.id}`,{business_date:draft.date,reason:draft.reason.trim(),expected_order_no:props.model.orderNo,expected_updated_at:props.model.updatedAt})
      const old=props.model.orderNo;props.model.orderNo=result.order_no;props.model.updatedAt=result.updated_at
      if(props.model.emailSubjectPreview)props.model.emailSubjectPreview=props.model.emailSubjectPreview.replace(old,result.order_no)
      emit('adjusted',result);await refresh()
    }else{
      const changes=props.model.projectDateAdjustments||[]
      if(changes.length>=50){error.value='当前新增项目已调整50次，请先保存项目';return}
      const entry={from_date:currentDate.value,to_date:draft.date,reason:draft.reason.trim(),previous_order_no:props.model.orderNo,actor_name:actor.value,occurred_at:businessDateTimeInputValue()+'+08:00',pending:true}
      if(encodeURIComponent(JSON.stringify([...changes,entry].map(({from_date,to_date,reason})=>({from_date,to_date,reason})))).length>6000){error.value='待保存的调整记录较多，请先保存项目，再继续调整日期';return}
      props.model.projectDate=draft.date;props.model.projectDateAdjustments=[...changes,entry]
      emit('adjusted',{project_date:draft.date})
    }
    draft.reason=''
    await nextTick();formRef.value?.clearValidate();acknowledgeUnsavedModel(draft)
  }catch(e){error.value=e.detail||e.message||'项目日期调整失败'}finally{saving.value=false}
}
onBeforeUnmount(()=>{sequence++})
</script>
<style scoped>.project-date-form{margin:20px 0}h3{font-size:16px;margin:18px 0 12px}</style>
