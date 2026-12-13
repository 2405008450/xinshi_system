<template>
  <el-config-provider :z-index="50000">
  <div v-if="reminders.length" class="meeting-countdown-host"><el-button v-for="meeting in reminders" :key="meeting.id" type="danger" @click="open(meeting.id)">{{meeting.meeting_no}} · {{meetingCountdown(meeting,clock)}} · {{meeting.topic}}</el-button></div>
  <DraggableFormDialog v-model="reminderVisible" title="会议倒计时提醒" width="min(720px, calc(100vw - 32px))" top="8vh" append-to-body non-modal :modal="false" :lock-scroll="false" :close-on-click-modal="false" :close-on-press-escape="false" class="meeting-reminder-dialog">
    <section v-for="meeting in reminders" :key="meeting.id" class="meeting-reminder-item">
      <strong>{{meeting.meeting_no}} · {{meeting.topic}}</strong><p class="meeting-reminder-clock" role="timer">{{meetingCountdown(meeting,clock)}}</p>
      <p>{{formatBusinessDateTime(meeting.start_at)}} · {{meeting.location||'未登记地点'}}</p><el-button type="primary" @click="open(meeting.id)">查看会议及回执</el-button>
    </section><template #footer><el-button @click="reminderVisible=false">收起提醒</el-button></template>
  </DraggableFormDialog>
  <DraggableFormDialog v-model="visible" title="会议安排" width="min(1450px, calc(100vw - 32px))" top="5vh" class="meeting-center-dialog" help-scope="none" append-to-body destroy-on-close :close-on-click-modal="false"><MeetingBoard v-if="visible" :initial-id="selectedId" /><template #footer><el-button @click="visible=false">关闭</el-button></template></DraggableFormDialog>
  </el-config-provider>
</template>
<script setup>
import {computed,defineAsyncComponent,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {meetingSummary} from '@/api/meetings'
import {meetingAttentionCount} from '@/utils/meetingAttention'
import {subscribe} from '@/utils/realtimeSocket'
import {meetingCountdown} from '@/utils/meetingTime'
import {formatBusinessDateTime} from '@/utils/dateTime'
const MeetingBoard=defineAsyncComponent(()=>import('./MeetingBoard.vue'))
const emit=defineEmits(['badge-change'])
const visible=ref(false),selectedId=ref(''),upcoming=ref([]),clock=ref(Date.now());let timer,tick,unsubscribe,pending=false,offset=0,stopped=false
const reminders=computed(()=>upcoming.value.filter(row=>meetingCountdown(row,clock.value)))
const reminderVisible=ref(false),announced=new Set()
watch(reminders,rows=>{if(!rows.length){reminderVisible.value=false;return}for(const row of rows){const key=[row.id,row.start_at,row.end_at].join(':');if(!announced.has(key)){announced.add(key);reminderVisible.value=true}}})
function open(id=''){reminderVisible.value=false;selectedId.value=id;visible.value=true}
function eventOpen(event){open(event.detail?.meetingId||'')}
async function refresh(){if(pending||document.hidden)return;pending=true;const sent=Date.now();try{const result=await meetingSummary();if(stopped)return;offset=Date.parse(result.server_now)-(sent+Date.now())/2;upcoming.value=result.upcoming;meetingAttentionCount.value=result.pending+(result.unread_notifications||0);emit('badge-change',meetingAttentionCount.value)}catch{/* 入口始终保留，弹窗内显示读取错误。 */}finally{pending=false}}
function wake(){refresh()}
onMounted(()=>{unsubscribe=subscribe('notification',payload=>{if(payload?.notification?.notification_type?.startsWith('meeting_'))refresh()});refresh();timer=setInterval(refresh,30000);tick=setInterval(()=>{clock.value=Date.now()+offset},1000);window.addEventListener('meeting-open',eventOpen);window.addEventListener('meetings-changed',wake);window.addEventListener('focus',wake);document.addEventListener('visibilitychange',wake)})
onBeforeUnmount(()=>{meetingAttentionCount.value=0;stopped=true;unsubscribe?.();clearInterval(timer);clearInterval(tick);window.removeEventListener('meeting-open',eventOpen);window.removeEventListener('meetings-changed',wake);window.removeEventListener('focus',wake);document.removeEventListener('visibilitychange',wake)})
</script>
<style>.meeting-reminder-dialog.el-dialog{display:flex;flex-direction:column;max-height:85vh;overflow:hidden}.meeting-reminder-dialog>.el-dialog__body{overflow-y:auto;min-height:0}.meeting-reminder-dialog>.el-dialog__header,.meeting-reminder-dialog>.el-dialog__footer{flex:none}.meeting-reminder-item{padding:12px 0;border-bottom:1px solid #e2e8f0}.meeting-reminder-clock{font-size:24px;font-weight:600;color:#b91c1c;font-variant-numeric:tabular-nums}</style>
<style scoped>.meeting-countdown-host{position:fixed;right:24px;bottom:24px;z-index:1800;display:flex;flex-direction:column;gap:6px;max-width:min(520px,calc(100vw - 48px))}.meeting-countdown-host .el-button{margin:0;white-space:normal;height:auto;min-height:38px;text-align:left}</style>
<style>.meeting-center-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.meeting-center-dialog .el-dialog__header,.meeting-center-dialog .el-dialog__footer{flex-shrink:0}.meeting-center-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}.meeting-center-dialog .el-dialog__footer{border-top:1px solid #e2e8f0;background:#f8fafc}</style>
