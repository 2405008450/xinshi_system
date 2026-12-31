<template>
 <DraggableFormDialog v-model="visible" title="确认实际会议时间与参与人员" width="min(1000px, calc(100vw - 32px))" top="5vh" append-to-body class="meeting-actual-dialog" :close-on-click-modal="false" :close-on-press-escape="!saving" :before-close="done=>{if(!saving)done()}">
  <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="确认实际会议时间与参与人员" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
  <div ref="body">
   <CollapsibleHint><el-alert title="为召开人及实际参与人员，按议程及个人分钟数合计各追加一条报告；已确认报告也追加，重复确认不重复生成。" type="info" :closable="false" /></CollapsibleHint>
   <el-alert v-if="error" :title="error" type="error" :closable="false" />
   <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
    <el-form-item label="正式开始时间（UTC+8）" prop="start"><el-date-picker v-model="form.start" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" format="YYYY-MM-DD HH:mm:ss" /></el-form-item>
    <el-form-item label="正式结束时间（UTC+8）" prop="end"><el-date-picker v-model="form.end" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" format="YYYY-MM-DD HH:mm:ss" /></el-form-item>
    <el-form-item label="实际参与人员（含召开人，可剔除未到人员）" prop="user_ids"><el-select v-model="form.user_ids" multiple filterable collapse-tags collapse-tags-tooltip :max-collapse-tags="10"><el-option v-for="p in people" :key="p.user_id" :value="p.user_id" :disabled="p.is_organizer" :label="`${p.name} · ${p.is_organizer?'召开人':p.response==='declined'?'回执不能参加':p.response==='pending'?'尚未回执':'可以参加'}`" /></el-select></el-form-item>
    <CollapsibleHint><p>召开人自动保留；回执不能参加者默认不选，尚未回执者默认保留。各议程可分别选择实际名单中的人员。</p></CollapsibleHint>
    <el-form-item label="议程及工时分配" prop="allocations"><div class="meeting-allocations">
     <section v-for="row in form.allocations" :key="row.agenda_index" class="meeting-allocation" data-dialog-field-search-group :data-dialog-field-search-group-title="`第${row.agenda_index+1}项议程`">
      <strong>议程{{row.agenda_index+1}}：{{row.content}}</strong>
      <el-form-item :label="`议程${row.agenda_index+1}参与人员`" :prop="`allocations.${row.agenda_index}.user_ids`" :rules="[{required:true,type:'array',min:1,message:'请选择议程参与人员'}]"><el-select v-model="row.user_ids" multiple filterable collapse-tags><el-option v-for="p in actualPeople" :key="p.user_id" :value="p.user_id" :label="p.name" /></el-select></el-form-item>
      <div class="meeting-allocation-uniform"><span>统一耗时（分钟）</span><el-input-number :model-value="row.minutes" @update:model-value="value=>{row.minutes=value;row.manualMinutes=true}" :min="1" :max="1440" :precision="0" :aria-label="`议程${row.agenda_index+1}统一分钟数`" /><el-button @click="row.user_minutes={}">应用给本议程所有人</el-button></div>
      <el-table :data="actualPeople.filter(p=>row.user_ids.includes(p.user_id))" size="small" border max-height="260"><el-table-column prop="name" label="参与人员" /><el-table-column label="个人耗时（分钟，可单独调整）" min-width="250"><template #default="{row:person}"><el-input-number :model-value="agendaPersonMinutes(row,person.user_id)" :min="1" :max="1440" :precision="0" :aria-label="`议程${row.agenda_index+1} ${person.name}分钟数`" @update:model-value="value=>row.user_minutes[person.user_id]=value" /></template></el-table-column></el-table>
     </section>
    </div></el-form-item>
    <el-descriptions title="各人填报合计" :column="2" border size="small"><el-descriptions-item v-for="p in actualPeople" :key="p.user_id" :label="p.name">{{meetingPersonMinutes(form.allocations,p.user_id)}} 分钟</el-descriptions-item></el-descriptions>
    <p>实际会议 {{durationMinutes}} 分钟。默认按实际起止时间均分议程工时。可手动调高或调低，允许超过会议时长，每人合计最多1440分钟。</p>
   </AppForm>
  </div>
  <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">确认并填入工作报告</el-button></template>
 </DraggableFormDialog>
</template>
<script setup>
import {computed,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AppForm from '@/components/common/AppForm.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import {meetingStamp} from '@/utils/meetingTime'
import {meetingReportTimes,refreshMeetingMinutes,meetingPeople,initialMeetingAllocations,agendaPersonMinutes,meetingPersonMinutes,meetingAllocationError,meetingAllocationPayload} from '@/utils/meetingAllocations'
import {confirmMeetingActual} from '@/api/meetings'
const props=defineProps({modelValue:Boolean,meeting:{type:Object,required:true}}),emit=defineEmits(['update:modelValue','saved'])
const visible=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
const form=reactive({start:'',end:'',user_ids:[],allocations:[]}),formRef=ref(),body=ref(),saving=ref(false),error=ref('')
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const people=computed(()=>meetingPeople(props.meeting)),actualPeople=computed(()=>people.value.filter(p=>form.user_ids.includes(p.user_id)))
const durationMinutes=computed(()=>Math.max(0,Math.ceil((Date.parse(meetingStamp(form.end))-Date.parse(meetingStamp(form.start)))/60000))||0)
const rules={start:[{required:true,message:'请填写正式开始时间'}],end:[{required:true,validator:(_r,value,done)=>done(value&&Date.parse(meetingStamp(value))>Date.parse(meetingStamp(form.start))?undefined:new Error('结束时间须晚于开始时间'))}],user_ids:[{required:true,type:'array',min:1,message:'请选择实际参会人员'}],allocations:[{validator:(_r,value,done)=>{const message=meetingAllocationError(value,form.user_ids,durationMinutes.value);done(message?new Error(message):undefined)}}]}
watch(()=>[visible.value,props.meeting.id],([open])=>{if(!open)return;const times=meetingReportTimes(props.meeting);Object.assign(form,{start:businessDateTimeInputValue(times.start).replace(' ','T'),end:businessDateTimeInputValue(times.end).replace(' ','T'),user_ids:people.value.filter(p=>p.is_organizer||p.response!=='declined').map(p=>p.user_id)});form.allocations=initialMeetingAllocations(props.meeting,form.user_ids,durationMinutes.value);error.value='';clearFieldSearch()},{immediate:true})
watch(durationMinutes,minutes=>{
 if(visible.value)refreshMeetingMinutes(form.allocations,minutes)
})
watch(()=>form.user_ids.slice(),(ids,previous=[])=>{if(!visible.value)return;if(props.meeting.organizer_id&&!ids.includes(props.meeting.organizer_id)){form.user_ids=[props.meeting.organizer_id,...ids];return}const added=ids.filter(id=>!previous.includes(id));for(const row of form.allocations){row.user_ids=row.user_ids.filter(id=>ids.includes(id));for(const id of added)if((id===props.meeting.organizer_id||props.meeting.agendas?.[row.agenda_index]?.same_people!==false)&&!row.user_ids.includes(id))row.user_ids.push(id)}},{flush:'sync'})
async function save(){if(saving.value)return;try{await formRef.value.validate()}catch{return}saving.value=true;const id=props.meeting.id;error.value='';try{const result=await confirmMeetingActual(id,{start_at:meetingStamp(form.start),end_at:meetingStamp(form.end),user_ids:form.user_ids,agenda_allocations:meetingAllocationPayload(form.allocations)});if(id!==props.meeting.id)return;ElMessage.success(result.already_confirmed?'该会议已确认，未重复填报':`已为${result.written_count}人按议程工时填入工作报告`);visible.value=false;emit('saved');window.dispatchEvent(new Event('meetings-changed'))}catch(e){error.value=e.detail||'确认失败，请重试'}finally{saving.value=false}}
</script>
<style scoped>.meeting-allocations{width:100%}.meeting-allocation{border:1px solid #dbe3ec;border-radius:8px;margin-bottom:14px;padding:12px;overflow-wrap:anywhere}.meeting-allocation>.el-form-item{margin-top:12px}.meeting-allocation-uniform{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:10px 0}.meeting-allocation strong{white-space:pre-wrap}.meeting-actual-dialog .el-select{width:100%}</style>
<style>.meeting-actual-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.meeting-actual-dialog>.el-dialog__header,.meeting-actual-dialog>.el-dialog__footer{flex:none}.meeting-actual-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.meeting-actual-dialog>.el-dialog__footer{background:#f8fafc;border-top:1px solid #e2e8f0}</style>
