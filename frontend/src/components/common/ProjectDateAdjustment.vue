<template>
  <el-button size="small" :disabled="disabled || saving" @click="open('date')">调整项目日期</el-button>
  <el-button size="small" :disabled="disabled || saving" @click="open('sequence')">修改订单号</el-button>
  <DraggableFormDialog v-model="visible" :title="title" width="min(920px, calc(100vw - 32px))" top="5vh" append-to-body :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="done => { if (!saving) done() }">
    <template #usage>
      <p v-if="isSequence">填写日期后的新流水号，前缀和日期保持不变。系统会自动补足三位，例如 12 显示为 012。重复或已被其他窗口占用的编号不可用。</p>
      <p v-else>项目日期决定订单号中的日期。核对当前订单号和日期后，选择要调整到的日期。</p>
      <p>填写调整原因，点击“{{ isSequence ? '确认修改' : '确认调整' }}”。新增项目的调整记录会在正式保存项目时一并保存。</p>
    </template>
    <el-alert v-if="model.id" type="warning" :closable="false" :title="isSequence ? '确认后立即保存，母订单改号会同步修改子订单编号。' : '确认后立即保存，订单号中的日期会随之改变。'" />
    <AppForm ref="formRef" :model="draft" :rules="rules" label-width="110px" data-auto-draft="off" class="project-date-form">
      <el-form-item label="当前订单号"><ReadonlyField :model-value="model.orderNo || '等待系统取号'" source="auto" /></el-form-item>
      <el-form-item label="当前项目日期"><ReadonlyField :model-value="currentDate || '原编号未包含可识别日期'" source="auto" /></el-form-item>
      <el-form-item v-if="!isSequence" label="调整为" prop="date"><el-date-picker v-model="draft.date" type="date" value-format="YYYY-MM-DD" :clearable="false" :disabled-date="invalidDate" aria-label="调整后的项目日期" /></el-form-item>
      <el-form-item v-else label="新流水号" prop="serial"><el-input-number v-model="draft.serial" :min="1" :max="999999" :precision="0" :step="1" :disabled="saving" aria-label="订单号新流水号" /></el-form-item>
      <el-form-item v-if="isSequence" label="修改后订单号"><ReadonlyField :model-value="numberPreview" source="auto" /></el-form-item>
      <el-form-item label="调整原因" prop="reason"><el-input v-model="draft.reason" type="textarea" :rows="3" maxlength="500" show-word-limit :placeholder="isSequence ? '请说明为什么修改订单号流水号' : '请说明为什么调整项目日期'" /></el-form-item>
      <el-form-item label="操作人"><ReadonlyField :model-value="actor" source="auto" /></el-form-item>
      <el-form-item label="操作时间"><span>确认时自动记录（UTC+8）</span></el-form-item>
    </AppForm>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <h3>{{ isSequence ? '订单号修改记录' : '项目日期调整记录' }}</h3>
    <el-table :data="records" v-loading="loading" border max-height="300" :empty-text="isSequence ? '暂无订单号修改记录' : '暂无项目日期调整记录'">
      <el-table-column v-if="!isSequence" prop="from_date" label="调整前日期" width="120" /><el-table-column v-if="!isSequence" prop="to_date" label="调整后日期" width="120" />
      <el-table-column prop="reason" label="调整原因" min-width="180" show-overflow-tooltip />
      <el-table-column prop="actor_name" label="操作人" width="100" />
      <el-table-column label="操作时间" min-width="175"><template #default="{row}">{{ formatBusinessDateTime(row.occurred_at) }}{{ row.pending ? '（待项目保存）' : '' }}</template></el-table-column>
      <el-table-column label="订单号" min-width="180"><template #default="{row}"><div v-if="row.previous_order_no">原：{{row.previous_order_no}}</div><div>{{row.order_no}}</div></template></el-table-column>
    </el-table>
    <template #footer><el-button :disabled="saving" @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="!canAdjust || loading" @click="submit">{{ isSequence ? '确认修改' : '确认调整' }}</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import api from '@/api'
import ReadonlyField from './ReadonlyField.vue'
import { businessDateTimeInputValue, formatBusinessDateTime } from '@/utils/dateTime'
import { registerProjectDateDraft, projectDateAdjustmentPayload } from '@/utils/projectDateDrafts'
import { changeBusinessNumberSequence } from '@/utils/businessNumberLeases'
import { hasPermission } from '@/utils/permission'
import { acknowledgeUnsavedModel } from '@/utils/windowUnsavedState'
const props=defineProps({kind:{type:String,required:true},model:{type:Object,required:true},disabled:Boolean})
const emit=defineEmits(['adjusted'])
onBeforeUnmount(registerProjectDateDraft(props.kind,props.model))
const visible=ref(false),saving=ref(false),loading=ref(false),error=ref(''),history=ref([]),formRef=ref()
const mode=ref('date'),isSequence=computed(()=>mode.value==='sequence'),title=computed(()=>isSequence.value?'修改订单号':'调整项目日期')
const draft=reactive({date:'',reason:'',serial:1})
const numberPreview=computed(()=>Number.isInteger(draft.serial)&&draft.serial>0?String(props.model.orderNo||'').replace(/-\d+$/,`-${String(draft.serial).padStart(3,'0')}`):'请输入新流水号')
const actor=computed(()=>localStorage.getItem('user_full_name')||localStorage.getItem('user_name')||'当前账号')
const canAdjust=computed(()=>!props.disabled && !props.model.parentProjectId && (!props.model.id || props.kind!=='annotation' || hasPermission('projects:order_no:write')))
function numberDate(number){const m=String(number||'').match(/^(?:TP|IP|AP|HP)-(\d{6}|\d{8})-\d+/);if(!m)return '';const v=m[1];return v.length===8?`${v.slice(0,4)}-${v.slice(4,6)}-${v.slice(6)}`:`20${v.slice(0,2)}-${v.slice(2,4)}-${v.slice(4)}`}
const currentDate=computed(()=>props.model.id?numberDate(props.model.orderNo):props.model.projectDate||numberDate(props.model.orderNo)||businessDateTimeInputValue().slice(0,10))
const records=computed(()=>props.model.id?history.value:[...(props.model.projectDateAdjustments||[])].filter(row=>(row.adjustment_type==='sequence')===isSequence.value).reverse())
watch(()=>props.model.orderNo,number=>{const items=props.model.projectDateAdjustments;if(!props.model.id&&items?.length&&items.at(-1).adjustment_type!=='sequence'&&numberDate(number)===items.at(-1).to_date)items.at(-1).order_no=number})
const rules={date:[{required:true,message:'请选择调整后的项目日期',trigger:'change'}],serial:[{required:true,type:'integer',min:1,max:999999,message:'请输入1至999999的整数流水号',trigger:'change'}],reason:[{required:true,whitespace:true,message:'请填写调整原因',trigger:'blur'}]}
const invalidDate=value=>{const year=value.getFullYear();return year<2000||year>2099}
let sequence=0
const endpoint=computed(()=>isSequence.value?'project-sequence':'project-date')
async function refresh(){const current=++sequence;loading.value=true;error.value='';try{const result=await api.get(`/business-numbers/${endpoint.value}/${props.kind}/${props.model.id}/history`);if(current===sequence)history.value=result.items||[]}catch(e){if(current===sequence)error.value=e.detail||e.message||'调整记录加载失败'}finally{if(current===sequence)loading.value=false}}
async function open(nextMode){if(saving.value)return;mode.value=nextMode;draft.date=currentDate.value;draft.serial=Number(String(props.model.orderNo||'').split('-').at(-1))||1;draft.reason='';visible.value=true;error.value='';history.value=[];await nextTick();formRef.value?.clearValidate();if(props.model.id)await refresh();if(!canAdjust.value)error.value=props.model.parentProjectId?'子订单编号跟随母订单，请在母订单窗口调整':'当前账号没有调整订单号的权限'}
async function submit(){
  if(saving.value||!canAdjust.value||!await formRef.value?.validate().catch(()=>false))return
  if(isSequence.value ? numberPreview.value===props.model.orderNo : draft.date===currentDate.value){error.value=isSequence.value?'修改后的流水号与当前流水号相同':'调整后的项目日期与当前日期相同';return}
  saving.value=true;error.value=''
  try{
    if(props.model.id){
      const result=await api.post(`/business-numbers/${endpoint.value}/${props.kind}/${props.model.id}`,{...(isSequence.value?{sequence:draft.serial}:{business_date:draft.date}),reason:draft.reason.trim(),expected_order_no:props.model.orderNo,expected_updated_at:props.model.updatedAt})
      const old=props.model.orderNo;props.model.orderNo=result.order_no;props.model.updatedAt=result.updated_at
      if(props.model.emailSubjectPreview)props.model.emailSubjectPreview=props.model.emailSubjectPreview.replace(old,result.order_no)
      emit('adjusted',result);await refresh()
    }else{
      const changes=props.model.projectDateAdjustments||[]
      if(changes.length>=50){error.value='当前新增项目已调整50次，请先保存项目';return}
      const entry={from_date:currentDate.value,to_date:isSequence.value?currentDate.value:draft.date,reason:draft.reason.trim(),previous_order_no:props.model.orderNo,actor_name:actor.value,occurred_at:businessDateTimeInputValue()+'+08:00',pending:true,...(isSequence.value?{adjustment_type:'sequence',order_no:numberPreview.value}:{})}
      if(encodeURIComponent(JSON.stringify(projectDateAdjustmentPayload([...changes,entry]))).length>6000){error.value='待保存的调整记录较多，请先保存项目，再继续调整';return}
      if(isSequence.value){entry.order_no=await changeBusinessNumberSequence(props.model,'orderNo',draft.serial,draft.reason.trim());if(props.model.emailSubjectPreview)props.model.emailSubjectPreview=props.model.emailSubjectPreview.replace(entry.previous_order_no,entry.order_no)}
      else props.model.projectDate=draft.date
      props.model.projectDateAdjustments=[...changes,entry]
      emit('adjusted',isSequence.value?{order_no:entry.order_no}:{project_date:draft.date})
    }
    draft.reason=''
    await nextTick();formRef.value?.clearValidate();acknowledgeUnsavedModel(draft)
  }catch(e){error.value=e.detail||e.message||'项目编号调整失败'}finally{saving.value=false}
}
onBeforeUnmount(()=>{sequence++})
</script>
<style scoped>.project-date-form{margin:20px 0}h3{font-size:16px;margin:18px 0 12px}</style>
