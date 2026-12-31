<template>
  <el-config-provider :z-index="50000">
  <div v-if="reminders.length" class="meeting-countdown-host"><el-button v-for="meeting in reminders" :key="meeting.id" type="danger" @click="open(meeting.id)">{{meeting.meeting_no}} · {{meetingCountdown(meeting,clock)}} · {{meeting.topic}}</el-button></div>
  <DraggableFormDialog v-if="showCountdown" v-model="reminderVisible" title="会议倒计时提醒" :minibar-title="reminderTitle" width="min(720px, calc(100vw - 32px))" top="8vh" append-to-body non-modal :modal="false" :lock-scroll="false" :close-on-click-modal="false" :close-on-press-escape="false" class="meeting-reminder-dialog">
    <section v-for="meeting in reminders" :key="meeting.id" class="meeting-reminder-item">
      <strong>{{meeting.meeting_no}} · {{meeting.topic}}</strong><p class="meeting-reminder-clock" role="timer">{{meetingCountdown(meeting,clock)}}</p>
      <p>{{formatBusinessDateTime(meeting.start_at)}} · {{meeting.location||'未登记地点'}}</p>
      <el-button v-if="meeting.is_organizer && meeting.status==='pending'" type="success"
        :loading="starting.has(meeting.id)" @click="startMeeting(meeting)">开始会议</el-button>
      <el-button type="primary" @click="open(meeting.id)">查看会议及回执</el-button>
    </section><template #footer><el-button @click="reminderVisible=false">收起提醒</el-button></template>
  </DraggableFormDialog>
  <DraggableFormDialog v-model="visible" title="会议安排" width="min(1450px, calc(100vw - 32px))" top="5vh" class="meeting-center-dialog" help-scope="none" append-to-body destroy-on-close :close-on-click-modal="false"><MeetingBoard v-if="visible" :initial-id="selectedId" /><template #footer><el-button @click="visible=false">关闭</el-button></template></DraggableFormDialog>
  </el-config-provider>
</template>
<script setup>
import {computed,defineAsyncComponent,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {ElMessage} from 'element-plus'
import {meetingSummary,updateMeetingStatus} from '@/api/meetings'
import {meetingAttentionCount} from '@/utils/meetingAttention'
import {subscribe} from '@/utils/realtimeSocket'
import {meetingCountdown} from '@/utils/meetingTime'
import {formatBusinessDateTime} from '@/utils/dateTime'
const MeetingBoard=defineAsyncComponent(()=>import('./MeetingBoard.vue'))
const emit=defineEmits(['badge-change'])
const props=defineProps({showCountdown:Boolean})
const visible=ref(false),selectedId=ref(''),upcoming=ref([]),clock=ref(Date.now());let timer,tick,unsubscribe,pending=false,offset=0,stopped=false
const reminders=computed(()=>props.showCountdown ? upcoming.value.filter(row=>meetingCountdown(row,clock.value)) : [])
const reminderTitle=computed(()=>{
 const rows=reminders.value
 if(!rows.length)return ''
 const label=meetingCountdown(rows[0],clock.value,true)
 return rows.length>1 ? label+'（共'+rows.length+'场）' : label
})
watch(()=>props.showCountdown,show=>{if(show)refresh()})
const reminderVisible=ref(false),announced=new Set()
watch(reminders,rows=>{if(!rows.length){reminderVisible.value=false;return}for(const row of rows){const key=[row.id,row.start_at,row.end_at].join(':');if(!announced.has(key)){announced.add(key);reminderVisible.value=true}}})
function open(id=''){reminderVisible.value=false;selectedId.value=id;visible.value=true}
function eventOpen(event){open(event.detail?.meetingId||'')}
const starting=ref(new Set())
async function startMeeting(meeting){
 const {id,status_version}=meeting
 if(!meeting.is_organizer||meeting.status!=='pending'||starting.value.has(id))return
 starting.value.add(id)
 try{
  const changed=await updateMeetingStatus(id,{status:'in_progress',version:status_version})
  if(stopped)return
  const row=upcoming.value.find(item=>item.id===id)
  if(row && row.status_version<=changed.status_version){
   row.status=changed.status
   row.status_version=changed.status_version
   row.status_started_at=changed.status_started_at
  }
  if(changed.server_now){
   offset=Date.parse(changed.server_now)-Date.now()
   clock.value=Date.now()+offset
  }
  ElMessage.success('会议已开始')
  window.dispatchEvent(new Event('meetings-changed'))
 }catch(e){
  ElMessage.error(e.detail||'开始会议失败，请重试')
  refresh(true)
 }finally{starting.value.delete(id)}
}
async function refresh(force=false){
 if((pending&&!force)||document.hidden||stopped)return
 const request=Symbol(),sent=Date.now()
 pending=request
 try{
  const result=await meetingSummary()
  if(stopped||pending!==request)return
  offset=Date.parse(result.server_now)-(sent+Date.now())/2
  upcoming.value=result.upcoming
  meetingAttentionCount.value=result.pending+(result.unread_notifications||0)
  emit('badge-change',meetingAttentionCount.value)
 }catch{/* 入口始终保留，弹窗内显示读取错误。 */}
 finally{if(pending===request)pending=false}
}
function wake(event){refresh(event.type==='meetings-changed')}
onMounted(()=>{unsubscribe=subscribe('notification',payload=>{if(payload?.notification?.notification_type?.startsWith('meeting_'))refresh()});refresh();timer=setInterval(refresh,30000);tick=setInterval(()=>{clock.value=Date.now()+offset},1000);window.addEventListener('meeting-open',eventOpen);window.addEventListener('meetings-changed',wake);window.addEventListener('focus',wake);document.addEventListener('visibilitychange',wake)})
onBeforeUnmount(()=>{meetingAttentionCount.value=0;stopped=true;unsubscribe?.();clearInterval(timer);clearInterval(tick);window.removeEventListener('meeting-open',eventOpen);window.removeEventListener('meetings-changed',wake);window.removeEventListener('focus',wake);document.removeEventListener('visibilitychange',wake)})
</script>
<style>.meeting-reminder-dialog.el-dialog{display:flex;flex-direction:column;max-height:85vh;overflow:hidden}.meeting-reminder-dialog>.el-dialog__body{overflow-y:auto;min-height:0}.meeting-reminder-dialog>.el-dialog__header,.meeting-reminder-dialog>.el-dialog__footer{flex:none}.meeting-reminder-item{padding:12px 0;border-bottom:1px solid #e2e8f0}.meeting-reminder-clock{font-size:24px;font-weight:600;color:#b91c1c;font-variant-numeric:tabular-nums}</style>
<style scoped>.meeting-countdown-host{position:fixed;right:24px;bottom:24px;z-index:1800;display:flex;flex-direction:column;gap:6px;max-width:min(520px,calc(100vw - 48px))}.meeting-countdown-host .el-button{margin:0;white-space:normal;height:auto;min-height:38px;text-align:left}</style>
<style>.meeting-center-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.meeting-center-dialog .el-dialog__header,.meeting-center-dialog .el-dialog__footer{flex-shrink:0}.meeting-center-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}.meeting-center-dialog .el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}</style>
