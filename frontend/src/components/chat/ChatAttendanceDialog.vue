<template>
<DraggableFormDialog :model-value="true" title="排班与考勤 · 团队概览" width="min(960px, calc(100vw - 32px))" top="5vh" class="chat-attendance-dialog" append-to-body @update:model-value="value=>!value&&emit('close')">
 <div v-loading="loading"><el-alert v-if="error" :title="error" type="error" :closable="false"/><p>{{data.day}} · 本周 {{data.week_start}} 至 {{data.week_end}}</p>
 <el-collapse v-model="expanded">
  <el-collapse-item name="leaves" :title="`今日请假人员（${data.leaves?.length||0}）`"><p v-for="(row,index) in data.leaves" :key="index">{{row.name}}：{{time(row.start_at)}} 至 {{time(row.end_at)}}</p><p v-if="!data.leaves?.length">暂无请假记录</p></el-collapse-item>
  <el-collapse-item name="delays" :title="`今日延迟到岗人员（${data.delays?.length||0}）`"><p v-for="row in data.delays" :key="row.name">{{row.name}}：由 {{time(row.original_start_at)}} 延迟至 {{time(row.requested_start)}}；下班顺延至 {{time(row.end_at)}}</p><p v-if="!data.delays?.length">暂无延迟到岗申请</p></el-collapse-item>
  <el-collapse-item name="home" :title="`今日居家办公人员（${data.home?.length||0}）`"><p v-for="row in data.home" :key="row.name">{{row.name}} · {{row.status}}</p><p v-if="!data.home?.length">暂无居家办公安排</p></el-collapse-item>
  <el-collapse-item name="weekly" title="本周班次安排">
   <div class="attendance-search">
    <el-radio-group v-model="weeklyView" aria-label="本周班次查看方式" @change="page=1">
     <el-radio-button value="department">按部门</el-radio-button>
     <el-radio-button value="shift">按班次</el-radio-button>
    </el-radio-group>
    <el-select v-model="departmentKeyword" aria-label="筛选排班部门" placeholder="全部部门" clearable filterable @change="query"><el-option v-for="department in departments" :key="department" :label="department" :value="department"/></el-select><el-input v-model="nameKeyword" aria-label="搜索排班人员" placeholder="搜索人员" clearable @keyup.enter="query"/><el-input v-model="shiftKeyword" aria-label="搜索排班班次" placeholder="搜索班次" clearable @keyup.enter="query"/><el-button type="primary" @click="query">查询</el-button><el-button @click="reset">重置</el-button></div>
   <section v-for="group in weeklyGroups" :key="group[weeklyView]" class="attendance-department"><h4>{{group[weeklyView]}}</h4><el-table :data="group.records" border><el-table-column prop="department" label="部门" min-width="120"/><el-table-column prop="dateLabel" label="适用日期" min-width="190"/><el-table-column prop="name" label="姓名" min-width="100"/><el-table-column prop="shift" label="班次" min-width="140"/><el-table-column label="时段" min-width="220"><template #default="{row}">{{(row.periods||[]).join(' / ')}}</template></el-table-column></el-table></section>
   <el-empty v-if="!weeklyRows.length" description="暂无匹配的班次安排"/>
   <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10,20,50]" :total="weeklyRows.length" layout="total, sizes, prev, pager, next" @size-change="page=1"/>
  </el-collapse-item>
  <el-collapse-item name="weekend" title="本周末值班人员">
   <section v-for="section in weekendSections" :key="section.night" class="weekend-duty">
    <h4>{{section.night?'周末夜间值班':'周末日间值班'}}</h4>
    <div v-for="group in section.departments" :key="group.department" class="weekend-department">
     <strong>{{group.department}}</strong>
     <div>
      <div v-for="(row,index) in group.records" :key="`${row.user_id||row.name}-${row.day}-${index}`" class="weekend-record">
       <span>{{row.day}}</span><span>{{row.name}}</span><span>{{row.shift}}</span><span>{{(row.periods||[]).join(' / ')}}</span>
      </div>
     </div>
    </div>
   </section>
   <p v-if="!weekendSections.length">暂无周末值班安排</p>
  </el-collapse-item>
 </el-collapse></div>
 <template #footer><el-button @click="load" :loading="loading">刷新</el-button><el-button @click="emit('close')">关闭</el-button><el-button type="primary" @click="navigate">前往工作台 · 排班与考勤</el-button></template>
</DraggableFormDialog>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import {computed,onMounted,onBeforeUnmount,ref,watch} from 'vue'
import {useRouter} from 'vue-router'
import api from '@/api'
import {formatBusinessDateTimeMinute as time} from '@/utils/dateTime'
import {filterWeeklyShifts,groupWeeklyPage,groupWeekendShifts} from '@/utils/chatAttendanceOverview'
const emit=defineEmits(['close','navigate']),router=useRouter(),data=ref({}),loading=ref(false),error=ref(''),expanded=ref(['leaves','delays'])
const weeklyView=ref('department')
const nameKeyword=ref(''),shiftKeyword=ref(''),departmentKeyword=ref(''),filters=ref({name:'',shift:'',department:''}),page=ref(1),pageSize=ref(10)
useFilterSession("components/chat/ChatAttendanceDialog.vue", { nameKeyword, shiftKeyword, departmentKeyword, filters, page, pageSize })

const departments=computed(()=>[...new Set((data.value.weekly||[]).map(row=>row.department||'未分配部门'))].sort())
const weeklyRows=computed(()=>filterWeeklyShifts(data.value.weekly||[],filters.value,weeklyView.value))
const weeklyGroups=computed(()=>groupWeeklyPage(weeklyRows.value,page.value,pageSize.value,weeklyView.value))
const weekendSections=computed(()=>groupWeekendShifts(data.value.weekend||[]))
let searchTimer
function query(){clearTimeout(searchTimer);filters.value={name:nameKeyword.value,shift:shiftKeyword.value,department:departmentKeyword.value};page.value=1}
function reset(){nameKeyword.value='';shiftKeyword.value='';departmentKeyword.value='';query()}
watch([nameKeyword,shiftKeyword],([name,shift],[previousName,previousShift])=>{clearTimeout(searchTimer);if((previousName&&!name)||(previousShift&&!shift))query();else searchTimer=setTimeout(query,400)})
watch(()=>weeklyRows.value.length,total=>{page.value=Math.min(page.value,Math.max(1,Math.ceil(total/pageSize.value)))})
onBeforeUnmount(()=>clearTimeout(searchTimer))
let controller,sequence=0
async function load(){controller?.abort();controller=new AbortController();const id=++sequence;loading.value=true;error.value='';try{const value=await api.get('/attendance/team-overview',{signal:controller.signal,timeout:60000});if(id===sequence)data.value=value}catch(e){if(id===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'排班概览加载失败，请重试'}finally{if(id===sequence)loading.value=false}}
function navigate(){router.push({path:'/workbench',query:{section:'attendance'}});emit('navigate');emit('close')}
onMounted(load);onBeforeUnmount(()=>{sequence++;controller?.abort()})
</script>
<style scoped>
.weekend-duty{container-type:inline-size;line-height:1.6;font-variant-numeric:tabular-nums}
.weekend-duty h4{margin:0;padding:5px 10px;background:#eff5fc;color:#304c70;border-left:3px solid #7295bf}
.weekend-duty+.weekend-duty{margin-top:10px}
.weekend-department{display:grid;grid-template-columns:7em minmax(0,1fr);gap:12px;padding:8px 12px;overflow-wrap:anywhere}
.weekend-department+.weekend-department{border-top:1px solid var(--el-border-color-light)}
.weekend-department strong{color:var(--el-text-color-primary)}
.weekend-record{display:grid;grid-template-columns:7em minmax(5em,1fr) 11em minmax(14em,1.6fr);column-gap:12px}
.weekend-record+.weekend-record{margin-top:4px}
@container (max-width: 740px){
 .weekend-department{grid-template-columns:minmax(0,1fr);gap:4px}
 .weekend-record{grid-template-columns:8em minmax(0,1fr)}
 .weekend-record+.weekend-record{margin-top:8px}
}
</style>
<style>.chat-attendance-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.chat-attendance-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden}.chat-attendance-dialog>.el-dialog__footer{flex:none;border-top:1px solid #dbe3ed}.attendance-search{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.attendance-search .el-input,.attendance-search .el-select{flex:1;min-width:130px}.attendance-department h4{margin:12px 0 6px}.chat-attendance-dialog .el-pagination{margin-top:12px;flex-wrap:wrap;gap:8px}</style>
