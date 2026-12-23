<template>
 <el-button :disabled="!desktop" @click="open">临时调整班次</el-button>
 <DraggableFormDialog v-model="visible" title="临时调整班次" width="min(800px, calc(100vw - 32px))" top="5vh" append-to-body class="temporary-shift-dialog" :before-close="close" :close-on-click-modal="false">
  <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="临时调整班次" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
  <div ref="body" v-loading="loading">
   <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
    <el-form-item label="调整日期（仅本人当天，其他日期不变）" prop="day"><el-date-picker v-model="form.day" type="date" value-format="YYYY-MM-DD" :disabled="saving" @change="load" /></el-form-item>
    <el-form-item label="当前生效班次"><ReadonlyField :model-value="shiftLabel(data.current_shift)" source="auto" /></el-form-item>
    <el-form-item label="目标班次" prop="shift_code"><el-select v-model="form.shift_code" :disabled="saving||loading||data.amendment_used" placeholder="选择目标班次"><el-option v-for="shift in data.choices||[]" :key="shift.code" :value="shift.code" :label="shiftLabel(shift)" /><el-option v-if="data.active" value="__restore__" label="恢复当前正式排班（取消本日临时调整）" /></el-select></el-form-item>
    <el-form-item label="调整原因" prop="reason"><el-input v-model="form.reason" type="textarea" :rows="3" maxlength="500" show-word-limit :disabled="saving||data.amendment_used" /></el-form-item>
   </AppForm>
   <CollapsibleHint><el-alert title="确认后立即生效，只调整本人所选日期；保留原始打卡时间，按新班次重算迟到、加班、请假及考勤统计。已存在的多组打卡如与新班次不兼容，将拒绝调整；不会更改长期排班或管培生身份。" type="info" :closable="false" /></CollapsibleHint>
   <CollapsibleHint><p>仍适用早餐、晚餐、居家有效工时及15分钟迟到宽限等规则。已有延迟上班或跨日顺延基准继续按相应规则核算。历史日期请联系行政与财务部。</p></CollapsibleHint>
   <el-alert v-if="error" :title="error" type="error" :closable="false" />
   <CollapsibleHint><el-alert :title="data.amendment_used?'本日临时调班已使用一次修改机会，不能再次修改。':'提交后可再修改一次，恢复正式排班也计入这一次机会；全部调整保留记录。'" type="info" :closable="false" /></CollapsibleHint><h4>本日调整记录</h4><el-table :data="data.history||[]" border max-height="220"><el-table-column label="时间" min-width="175"><template #default="{row}">{{formatBusinessDateTime(row.at)}}</template></el-table-column><el-table-column prop="actor_name" label="调整人" min-width="110" /><el-table-column prop="before" label="原班次" min-width="100" /><el-table-column prop="after" label="调整后" min-width="100" /><el-table-column prop="reason" label="原因" min-width="160" show-overflow-tooltip /></el-table>
  </div>
  <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :disabled="loading||!data.ready||!data.current_shift||data.amendment_used" :loading="saving" @click="submit">{{data.history?.length?'保存唯一一次修改并重算':'确认调整并重算'}}</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import { createUuid } from '@/utils/uuid'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {ref,reactive,onBeforeUnmount} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getTemporaryShift,saveTemporaryShift} from '@/api/attendance'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import {chatClientType} from '@/utils/chatDevice'
const emit=defineEmits(['saved']),desktop=chatClientType(navigator)==='desktop'
const visible=ref(false),loading=ref(false),saving=ref(false),error=ref(''),data=ref({}),formRef=ref(),body=ref()
const form=reactive({id:'temporary-shift',client_id:'',day:'',shift_code:'',reason:''})
const rules={day:[{required:true,message:'请选择调整日期'}],shift_code:[{required:true,message:'请选择目标班次'}],reason:[{required:true,whitespace:true,message:'请填写临时调班原因'}]}
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const shiftLabel=shift=>shift?`${shift.label} · ${shift.periods?.join(' / ')||'不设固定时间'}`:'未安排有效班次'
let sequence=0,controller
async function load(){controller?.abort();controller=new AbortController();const seq=++sequence;loading.value=true;error.value='';data.value={};form.shift_code='';form.client_id=createUuid();try{const result=await getTemporaryShift(form.day,{signal:controller.signal});if(seq===sequence){data.value=result;if(!result.ready)error.value='临时调班记录表尚未初始化'}}catch(e){if(seq===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'读取班次失败'}finally{if(seq===sequence)loading.value=false}}
function open(){form.day=businessDateTimeInputValue(new Date()).slice(0,10);form.reason='';clearFieldSearch();visible.value=true;load()}
function close(done){if(!saving.value)done()}
async function submit(){if(saving.value||loading.value||!await formRef.value.validate().catch(()=>false))return;const target=form.shift_code==='__restore__'?'当前正式排班':shiftLabel(data.value.choices.find(row=>row.code===form.shift_code));saving.value=true;error.value='';try{await ElMessageBox.confirm(`${form.day}：${shiftLabel(data.value.current_shift)} → ${target}。确认后立即生效，并重算本日考勤；原始打卡时间保留。`,'确认临时调班',{confirmButtonText:'确认调整',cancelButtonText:'返回核对',type:'warning'});const result=await saveTemporaryShift({client_id:form.client_id,day:form.day,shift_code:form.shift_code==='__restore__'?null:form.shift_code,reason:form.reason,expected_revision:data.value.revision||null});ElMessage.success(result.message);visible.value=false;emit('saved');window.dispatchEvent(new Event('attendance-clock-changed'))}catch(e){if(e!=='cancel'&&e!=='close')error.value=typeof e.detail==='string'?e.detail:'调整未确认成功，请刷新班次后核对'}finally{saving.value=false}}
onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style>.temporary-shift-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.temporary-shift-dialog>.el-dialog__header,.temporary-shift-dialog>.el-dialog__footer{flex:none}.temporary-shift-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.temporary-shift-dialog>.el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}.temporary-shift-dialog .el-select{width:100%}.temporary-shift-dialog p{font-size:13px;line-height:1.7;color:#64748b}</style>
