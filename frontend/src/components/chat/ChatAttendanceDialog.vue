<template>
<DraggableFormDialog :model-value="true" title="排班与考勤 · 团队概览" width="min(960px, calc(100vw - 32px))" top="5vh" class="chat-attendance-dialog" append-to-body @update:model-value="value=>!value&&emit('close')">
 <div v-loading="loading"><el-alert v-if="error" :title="error" type="error" :closable="false"/><p>{{data.day}} · 本周 {{data.week_start}} 至 {{data.week_end}}</p>
 <el-collapse v-model="expanded">
  <el-collapse-item name="leaves" :title="`今日请假人员（${data.leaves?.length||0}）`"><p v-for="(row,index) in data.leaves" :key="index">{{row.name}}：{{time(row.start_at)}} 至 {{time(row.end_at)}}</p><p v-if="!data.leaves?.length">暂无请假记录</p></el-collapse-item>
  <el-collapse-item name="delays" :title="`今日延迟到岗人员（${data.delays?.length||0}）`"><p v-for="row in data.delays" :key="row.name">{{row.name}}：由 {{time(row.original_start_at)}} 延迟至 {{time(row.requested_start)}}；下班顺延至 {{time(row.end_at)}}</p><p v-if="!data.delays?.length">暂无延迟到岗申请</p></el-collapse-item>
  <el-collapse-item name="home" :title="`今日居家办公人员（${data.home?.length||0}）`"><p v-for="row in data.home" :key="row.name">{{row.name}} · {{row.status}}</p><p v-if="!data.home?.length">暂无居家办公安排</p></el-collapse-item>
  <el-collapse-item name="weekly" title="本周班次安排"><el-table :data="data.weekly||[]" border><el-table-column prop="day" label="日期"/><el-table-column prop="name" label="姓名"/><el-table-column prop="shift" label="班次"/><el-table-column label="时段"><template #default="{row}">{{row.periods.join(' / ')}}</template></el-table-column></el-table></el-collapse-item>
  <el-collapse-item name="weekend" title="本周末值班人员"><p v-for="(row,index) in data.weekend" :key="index">{{row.day}} · {{row.name}} · {{row.shift}} · {{row.periods.join(' / ')}}</p><p v-if="!data.weekend?.length">暂无周末值班安排</p></el-collapse-item>
 </el-collapse></div>
 <template #footer><el-button @click="load" :loading="loading">刷新</el-button><el-button @click="emit('close')">关闭</el-button><el-button type="primary" @click="navigate">前往工作台 · 排班与考勤</el-button></template>
</DraggableFormDialog>
</template>
<script setup>
import {onMounted,onBeforeUnmount,ref} from 'vue'
import {useRouter} from 'vue-router'
import api from '@/api'
import {formatBusinessDateTimeMinute as time} from '@/utils/dateTime'
const emit=defineEmits(['close','navigate']),router=useRouter(),data=ref({}),loading=ref(false),error=ref(''),expanded=ref(['leaves','delays'])
let controller,sequence=0
async function load(){controller?.abort();controller=new AbortController();const id=++sequence;loading.value=true;error.value='';try{const value=await api.get('/attendance/team-overview',{signal:controller.signal,timeout:60000});if(id===sequence)data.value=value}catch(e){if(id===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'排班概览加载失败，请重试'}finally{if(id===sequence)loading.value=false}}
function navigate(){router.push({path:'/workbench',query:{section:'attendance'}});emit('navigate');emit('close')}
onMounted(load);onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style>.chat-attendance-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.chat-attendance-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.chat-attendance-dialog>.el-dialog__footer{flex:none;border-top:1px solid #dbe3ed}</style>
