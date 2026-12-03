<template>
  <section class="dinner-statistics">
    <header>
      <strong>晚餐时间与次数统计</strong>
      <el-radio-group v-model="period" aria-label="晚餐统计周期" @change="query"><el-radio-button value="week">每周</el-radio-button><el-radio-button value="month">每月</el-radio-button></el-radio-group>
      <el-date-picker v-model="anchor" :type="period==='month'?'month':'date'" value-format="YYYY-MM-DD" :clearable="false" aria-label="晚餐统计日期" @change="query" />
      <template v-if="standalone"><el-input v-model="nameFilter" clearable placeholder="搜索姓名或账号，多关键词" aria-label="晚餐统计人员搜索" @keyup.enter="query" /><el-select v-model="deptFilter" clearable filterable placeholder="全部部门" aria-label="晚餐统计部门" @change="query"><el-option v-for="dept in directory.departments" :key="dept.id" :label="dept.name" :value="dept.id" /></el-select></template>
      <el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button><el-button @click="helpVisible=true">帮助</el-button>
      <span v-if="result">{{result.date_from}} 至 {{result.date_to}}</span>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading">
      <el-empty v-if="!result?.items?.length&&!loading" description="当前范围暂无人员" />
      <DepartmentPagedList :items="result?.items||[]" grouped server hide-pagination v-slot="{rows}">
        <el-table :data="rows" border>
          <el-table-column prop="name" label="姓名" min-width="130" />
          <el-table-column :label="period==='week'?'本周用晚餐次数':'本月用晚餐次数'" min-width="145"><template #default="{row}">{{row.eaten_days}} 次</template></el-table-column>
          <el-table-column :label="period==='week'?'本周晚餐累计时间':'本月晚餐累计时间'" min-width="165"><template #default="{row}">{{durationLabel(row.dinner_minutes)}}</template></el-table-column>
          <el-table-column label="历史未记录" width="125"><template #default="{row}">{{row.missing_count}} 份报告</template></el-table-column>
          <el-table-column label="每日明细" min-width="360"><template #default="{row}"><div class="dinner-days"><span v-for="day in row.days" :key="day.date">{{day.date}} · {{day.eaten==null?'未记录':day.eaten?`${day.start}—${day.end}（${day.minutes}分钟，1次）`:'未用晚餐'}}</span><span v-if="!row.days.length">暂无已确认报告</span></div></template></el-table-column>
        </el-table>
      </DepartmentPagedList>
    </div>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" :total="result?.total||0" layout="total,sizes,prev,pager,next" @current-change="load" @size-change="query" />
    <p class="dinner-basis">{{result?.basis}} 加班仍沿用现有晚餐固定扣20分钟规则，不再按本表实际时长重复扣除。</p>
    <WorkReportHelp v-if="helpVisible" v-model="helpVisible" />
  </section>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import {defineAsyncComponent,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import DepartmentPagedList from '@/components/common/DepartmentPagedList.vue'
import {getReportDinnerStatistics,getReportReviewDirectory} from '@/api/tasks'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import {durationLabel} from '@/utils/attendance'
import {subscribe} from '@/utils/realtimeSocket'
const WorkReportHelp=defineAsyncComponent(()=>import('./WorkReportHelp.vue'))
const props=defineProps({departmentId:String,keyword:String,senderId:String,standalone:Boolean})
const period=ref('week'),anchor=ref(businessDateTimeInputValue().slice(0,10)),page=ref(1),pageSize=ref(20),result=ref(null),loading=ref(false),error=ref(''),helpVisible=ref(false),nameFilter=ref(''),deptFilter=ref(''),directory=ref({departments:[]})
useFilterSession("views/schedule/components/ReportDinnerStatistics.vue", { page, pageSize, nameFilter, deptFilter })

let controller,sequence=0,timer
async function load(){if(!anchor.value)return;controller?.abort();controller=new AbortController();const current=++sequence;loading.value=true;error.value='';try{const data=await getReportDinnerStatistics({period:period.value,anchor:anchor.value,department_id:(props.standalone?deptFilter.value:props.departmentId)||undefined,keyword:(props.standalone?nameFilter.value:props.keyword)||undefined,sender_id:props.senderId||undefined,page:page.value,page_size:pageSize.value},{signal:controller.signal});if(current===sequence)result.value=data}catch(e){if(current===sequence&&e.code!=='ERR_CANCELED'){result.value=null;error.value=e.detail||'读取晚餐统计失败'}}finally{if(current===sequence)loading.value=false}}
function query(){clearTimeout(timer);page.value=1;return load()}
function reset(){nameFilter.value='';deptFilter.value='';period.value='week';anchor.value=businessDateTimeInputValue().slice(0,10);query()}
watch(()=>[props.departmentId,props.keyword,props.senderId],query)
watch(nameFilter,value=>{clearTimeout(timer);if(!value.trim())query();else timer=setTimeout(query,400)})
const stop=subscribe('daily_report_updated',load)
onMounted(async()=>{load();window.addEventListener('focus',load);window.addEventListener('work-report-lunch-changed',load);if(props.standalone){try{directory.value=await getReportReviewDirectory()}catch{}}})
onBeforeUnmount(()=>{sequence++;controller?.abort();clearTimeout(timer);stop();window.removeEventListener('focus',load);window.removeEventListener('work-report-lunch-changed',load)})
</script>
<style scoped>
.dinner-statistics{display:grid;gap:14px}.dinner-statistics>header{display:flex;align-items:center;flex-wrap:wrap;gap:12px}.dinner-statistics>header :deep(.el-input),.dinner-statistics>header :deep(.el-select){width:200px}.dinner-statistics>header :deep(.el-date-editor){width:170px}.dinner-days{display:flex;flex-wrap:wrap;gap:8px 16px;max-height:160px;overflow-y:auto}.dinner-department h4{background:#f1f5f9;margin:0;padding:12px}.dinner-basis{color:#64748b;font-size:13px}
</style>
