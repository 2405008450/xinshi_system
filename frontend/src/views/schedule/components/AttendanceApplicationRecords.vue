<template>
 <section class="application-records">
  <header><strong>{{title}}记录</strong><el-button link @click="load">刷新</el-button><span>提交后本人可修改一次，修改前后内容永久留档。</span></header>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <el-table :data="rows" v-loading="loading" border max-height="300">
   <el-table-column v-if="admin" prop="user_name" label="申请人" min-width="110" /><el-table-column label="申请时间段" min-width="220"><template #default="{row}">{{windowLabel(row)}}</template></el-table-column>
   <el-table-column prop="reason" label="事由" min-width="150" show-overflow-tooltip />
   <el-table-column v-if="kind==='comp_time'" label="状态" width="100"><template #default="{row}">{{({pending:'待审批',approved:'已批准',cancelled:'已撤回',rejected:'已拒绝'})[row.status]||row.status}}</template></el-table-column><el-table-column label="修改机会" width="110"><template #default="{row}">{{row.amendment_used?'已使用':'剩余1次'}}</template></el-table-column>
   <el-table-column label="详情" fixed="right" width="100"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" :title="title+'详情'"><div class="application-history"><el-descriptions :column="2" border size="small"><el-descriptions-item label="申请时间段">{{windowLabel(row)}}</el-descriptions-item><el-descriptions-item label="提交时间">{{formatBusinessDateTime(row.created_at)}}</el-descriptions-item><el-descriptions-item label="事由" :span="2">{{row.reason||'-'}}</el-descriptions-item></el-descriptions><h4>修改记录</h4><p v-if="!row.history.length">暂无修改</p><article v-for="change in row.history" :key="change.created_at"><p>{{change.actor_name}} · {{formatBusinessDateTime(change.created_at)}}</p><el-descriptions :column="2" border size="small"><el-descriptions-item label="修改前时间段">{{windowLabel(change.before)}}</el-descriptions-item><el-descriptions-item label="修改后时间段">{{windowLabel(change.after)}}</el-descriptions-item><el-descriptions-item label="修改前事由">{{change.before.reason}}</el-descriptions-item><el-descriptions-item label="修改后事由">{{change.after.reason}}</el-descriptions-item><el-descriptions-item v-if="change.before.minutes!=null" label="修改前分钟数">{{change.before.minutes}}</el-descriptions-item><el-descriptions-item v-if="change.after.minutes!=null" label="修改后分钟数">{{change.after.minutes}}</el-descriptions-item></el-descriptions></article></div><template #reference><el-button link type="primary">查看详情</el-button></template></el-popover></template></el-table-column>
   <el-table-column v-if="!admin" label="操作" fixed="right" width="100"><template #default="{row}"><el-button v-if="row.can_amend" link type="primary" :disabled="kind==='comp_time'&&!desktop" @click="edit(row)">修改一次</el-button><span v-else>{{row.amendment_used?'已修改':'不可修改'}}</span></template></el-table-column>
  </el-table>
  <DraggableFormDialog v-model="visible" :title="title+'修改（仅一次）'" width="min(760px, calc(100vw - 32px))" top="5vh" append-to-body class="application-amend-dialog" :close-on-click-modal="false" :before-close="close">
   <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="title+'修改（仅一次）'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
   <div ref="body"><AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
    <el-form-item v-if="kind==='delay'" label="预计上班时间（UTC+8）" prop="requested_start"><el-date-picker v-model="form.requested_start" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving" /></el-form-item>
    <template v-else><el-form-item label="开始时间（UTC+8）" prop="start_at"><el-date-picker v-model="form.start_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving" /></el-form-item><el-form-item label="结束时间（UTC+8）" prop="end_at"><el-date-picker v-model="form.end_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving" /></el-form-item></template>
    <el-form-item label="申请事由" prop="reason"><el-input v-model="form.reason" type="textarea" :rows="4" :maxlength="kind==='delay'?1000:500" :disabled="saving" /></el-form-item>
   </AppForm><el-alert title="成功保存后将用掉唯一一次修改机会；失败不会消耗。原申请和修改后内容均保留。" type="warning" :closable="false" /><el-alert v-if="saveError" :title="saveError" type="error" :closable="false" /></div>
   <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">确认修改并保留记录</el-button></template>
  </DraggableFormDialog>
 </section>
</template>
<script setup>
import { createUuid } from '@/utils/uuid'
import {ref,reactive,computed,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getAttendanceApplicationRecords,amendAttendanceApplication} from '@/api/attendance'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {chatClientType} from '@/utils/chatDevice'
const props=defineProps({kind:{type:String,required:true},admin:Boolean}),emit=defineEmits(['saved'])
const title=computed(()=>({delay:'延迟上班申请',leave:'请假申请',comp_time:'调休申请'})[props.kind]),desktop=chatClientType(navigator)==='desktop'
const rows=ref([]),loading=ref(false),error=ref(''),visible=ref(false),saving=ref(false),saveError=ref(''),current=ref(),formRef=ref(),body=ref()
const form=reactive({requested_start:'',start_at:'',end_at:'',reason:''})
const rules=computed(()=>({reason:[{required:true,whitespace:true,message:'请填写申请事由'}],...(props.kind==='delay'?{requested_start:[{required:true,message:'请选择预计上班时间'}]}:{start_at:[{required:true,message:'请选择开始时间'}],end_at:[{required:true,message:'请选择结束时间'},{validator:(_,value,cb)=>cb(value<=form.start_at?new Error('结束时间须晚于开始'):undefined)}]})}))
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
let controller,sequence=0,clientId=''
const windowLabel=row=>row.requested_start?formatBusinessDateTime(row.requested_start):`${formatBusinessDateTime(row.start_at)} 至 ${formatBusinessDateTime(row.end_at)}`
async function load(){controller?.abort();controller=new AbortController();const id=++sequence;loading.value=true;error.value='';try{const data=await getAttendanceApplicationRecords(props.kind,props.admin,{signal:controller.signal});if(id===sequence)rows.value=data.items}catch(e){if(id===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'读取申请记录失败'}finally{if(id===sequence)loading.value=false}}
function edit(row){current.value=row;Object.assign(form,{requested_start:row.requested_start?.slice(0,19)||'',start_at:row.start_at?.slice(0,19)||'',end_at:row.end_at?.slice(0,19)||'',reason:row.reason});clientId=createUuid();saveError.value='';clearFieldSearch();visible.value=true}
function close(done){if(!saving.value)done()}
async function save(){if(saving.value||!await formRef.value.validate().catch(()=>false))return;saving.value=true;saveError.value='';try{const data={client_id:clientId,expected_revision:current.value.revision,reason:form.reason,...(props.kind==='delay'?{requested_start:form.requested_start+'+08:00'}:{start_at:form.start_at+'+08:00',end_at:form.end_at+'+08:00'})};const result=await amendAttendanceApplication(props.kind,current.value.id,data);ElMessage.success(result.message);visible.value=false;load();emit('saved');window.dispatchEvent(new Event('attendance-leave-changed'));window.dispatchEvent(new Event('attendance-clock-changed'));window.dispatchEvent(new Event('annual-leave-changed'))}catch(e){saveError.value=typeof e.detail==='string'?e.detail:'修改未保存，请核对后重试'}finally{saving.value=false}}
onMounted(load);onBeforeUnmount(()=>{sequence++;controller?.abort()})
defineExpose({reload:load})
</script>
<style scoped>.application-records{margin-top:16px}.application-records>header{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px}.application-records header span{font-size:12px;color:#64748b}.application-history{max-height:560px;overflow:auto;overflow-wrap:anywhere}.application-history article{margin-bottom:16px}</style>
<style>.application-amend-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.application-amend-dialog>.el-dialog__header,.application-amend-dialog>.el-dialog__footer{flex:none}.application-amend-dialog>.el-dialog__body{flex:1;min-height:0;overflow:auto}.application-amend-dialog .el-date-editor{width:100%}.application-amend-dialog>.el-dialog__footer{background:#f8fafc;border-top:1px solid #e2e8f0}</style>
