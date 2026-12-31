<template>
  <section class="received-reports">
    <div class="filters"><el-button @click="helpVisible=true">帮助</el-button><el-input v-model="keyword" clearable placeholder="搜索姓名或账号，可输入多个关键词" aria-label="搜索报告姓名" @keyup.enter="query" /><el-select v-model="departmentId" filterable clearable placeholder="部门" aria-label="筛选报告部门" @change="query"><el-option v-for="department in directory.departments" :key="department.id" :value="department.id" :label="department.name" /></el-select><el-select v-model="senderId" filterable clearable placeholder="指定人员" aria-label="筛选发送报告人" @change="query"><el-option v-for="person in directory.people" :key="person.id" :value="person.id" :label="`${person.name}（${person.username}）`" /></el-select><el-button @click="query">查询</el-button><el-button @click="reset">重置</el-button></div>
    <el-tabs v-model="active" class="report-subtabs">
      <template v-if="!statisticsOnly">
      <el-tab-pane label="工作报告列表" name="reports">
      <div class="report-content-search">
        <el-input v-model="contentKeyword" clearable maxlength="1000" placeholder="搜索全部报告内容：客户、项目、具体任务等；空格分隔多个关键词" aria-label="搜索全部工作报告内容" @keyup.enter="query" />
        <el-button @click="query">查询内容</el-button>
        <el-popover title="查询说明" trigger="click" placement="bottom-start" width="min(340px, calc(100vw - 32px))">
          <template #reference><el-button link type="primary">查询说明</el-button></template>
          <div>在有权查看的已确认报告中跨字段匹配全部关键词。</div>
          <div>上周为周一至周日，上个月为完整自然月。</div>
        </el-popover>
        <div class="report-actions"><el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" @change="changeReportDates" /><el-button :disabled="!selectedRows.length" @click="selectedRows.forEach(row=>idleOnly?openIdle(row):open(row))">打开所选报告（{{selectedRows.length}}）</el-button><el-switch v-model="parallel" active-text="并排查看" aria-label="并排查看报告" /><el-button v-if="windows.length" @click="windows=[]">关闭全部窗口（{{windows.length}}）</el-button></div>
      </div>
      <div class="report-date-shortcuts" aria-label="工作报告快捷日期"><el-button v-for="preset in receivedReportDatePresets" :key="preset.key" :type="activeDatePreset===preset.key?'primary':'default'" :plain="activeDatePreset!==preset.key" @click="chooseDatePreset(preset.key)">{{preset.label}}</el-button></div>
      <p v-if="appliedContentKeyword" class="department-group-note">匹配内容显示在对应报告下方；点击匹配内容或“打开报告窗口”可定位。日期范围由上方快捷键或日期框控制。</p>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <button v-if="idleOverLimitCount || idleOnly" type="button" class="report-idle-warning" :disabled="loading" @click="toggleIdleReports">
        <el-alert type="error" show-icon :closable="false">
          <template #title>当前范围内有 {{idleOverLimitCount}} 份报告的每日休息时间超过 60 分钟
            <span>{{idleOnly?'返回全部报告':idleOverLimitCount===1?'打开报告':'查看超时报告'}}</span>
          </template>
        </el-alert>
      </button>
      <div v-loading="loading" class="report-department-groups">
      <CollapsibleHint><p class="department-group-note">按主部门、人员排列，同一人的报告按日期倒序放在一起。</p></CollapsibleHint>
      <el-empty v-if="!rows.length&&!loading" description="当前范围内暂无有权查看的已确认报告" />
      <section v-for="group in departmentGroups" :key="group.name" class="report-department-group">
      <header class="department-group-heading"><strong>{{group.name}}</strong><span>本页 {{group.rows.length}} 份报告</span></header>
      <el-table :data="group.rows" border row-key="id" :expand-row-keys="appliedContentKeyword?group.rows.map(row=>row.id):[]" @selection-change="value=>selectDepartmentRows(group.name,value)"><el-table-column v-if="appliedContentKeyword" type="expand"><template #default="{row}"><section class="report-search-matches"><strong>匹配内容（{{row.search_match_count||0}}处）</strong><button v-for="(match,index) in row.search_matches||[]" :key="index" type="button" @click="open(row,match)"><span>{{match.target.kind==='item'?'第'+(match.target.index+1)+'项 · ':match.target.kind==='unfinished'?'未完成任务 · ':''}}{{match.label}}：</span>{{match.text}}</button><p v-if="row.search_match_count>60">显示前60处匹配内容，打开报告可查看完整内容。</p></section></template></el-table-column><el-table-column type="selection" width="45" /><el-table-column prop="user_name" label="姓名" min-width="140" /><el-table-column prop="report_date" label="报告日期" width="140" /><el-table-column label="合计耗时" width="120"><template #default="{row}">{{durationLabel(row.duration_minutes)}}</template></el-table-column><el-table-column label="当日休息" width="125"><template #default="{row}"><strong :class="{'idle-danger':row.idle_minutes>60}">{{row.idle_minutes==null?'未填写':row.idle_minutes+'分钟'}}</strong></template></el-table-column>
      <el-table-column label="本周休息合计" width="140"><template #default="{row}"><span :title="row.week_date_from+' 至 '+row.week_date_to">{{row.week_idle_minutes==null?'暂无已填数据':row.week_idle_minutes+'分钟'}}</span></template></el-table-column>
      <el-table-column label="本周日均休息" width="140">
        <template #default="{row}"><span :title="row.week_date_from+' 至 '+row.week_date_to+'，按本人已填休息时间的工作日计算'">{{row.week_average_idle_minutes==null?'暂无已填数据':Number(row.week_average_idle_minutes).toFixed(2)+'分钟'}}</span></template>
      </el-table-column>
      <el-table-column label="本月休息合计" width="140"><template #default="{row}"><span :title="row.month_date_from+' 至 '+row.month_date_to">{{row.month_idle_minutes==null?'暂无已填数据':row.month_idle_minutes+'分钟'}}</span></template></el-table-column>
      <el-table-column label="本月日均休息" width="140">
        <template #default="{row}"><span :title="row.month_date_from+' 至 '+row.month_date_to+'，按本人已填休息时间的工作日计算'">{{row.month_average_idle_minutes==null?'暂无已填数据':Number(row.month_average_idle_minutes).toFixed(2)+'分钟'}}</span></template>
      </el-table-column>
      <el-table-column label="日报提示" min-width="235"><template #default="{row}"><div class="report-daily-flags"><el-button v-if="row.idle_minutes>60" type="danger" link @click="openIdle(row)">休息超过60分钟</el-button><el-tag v-if="row.has_lunch_work" type="primary" class="lunch-work-tag">有中午工作</el-tag><span v-if="!(row.idle_minutes>60)&&!row.has_lunch_work">—</span></div></template></el-table-column>
      <el-table-column label="上班时间" min-width="180"><template #default="{row}">{{row.clock_in?formatBusinessDateTime(row.clock_in):row.clock_available===false?'打卡记录暂不可用':'未打卡'}}</template></el-table-column><el-table-column label="提交时间" min-width="180"><template #default="{row}">{{formatBusinessDateTime(row.finalized_at)}}</template></el-table-column><el-table-column label="班次" min-width="140"><template #default="{row}"><span :title="row.shift?.periods?.join(' / ')">{{row.shift?.label || '未安排'}}</span></template></el-table-column><el-table-column label="对比 / 反馈" width="140" fixed="right"><template #default="{row}"><el-button link type="primary" @click="idleOnly?openIdle(row):open(row)">打开报告窗口</el-button></template></el-table-column></el-table>
      </section>
      </div>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" :total="total" layout="total,sizes,prev,pager,next" @current-change="load" @size-change="page=1;load()" />
    </el-tab-pane><el-tab-pane v-if="directory.can_audit_categories" label="自定义分类新增记录" name="category-audit" lazy><ReportCategoryAudit /></el-tab-pane><el-tab-pane v-if="directory.can_manage_dinner" label="晚餐时间统计" name="dinner-statistics" lazy><ReportDinnerStatistics :department-id="departmentId" :keyword="appliedKeyword" :sender-id="senderId" /></el-tab-pane><el-tab-pane label="休息时间统计" name="idle-statistics" lazy><ReportIdleStatistics :department-id="departmentId" :keyword="appliedKeyword" :sender-id="senderId" /></el-tab-pane>
    <el-tab-pane label="加班时间统计" name="overtime-statistics" lazy><ReportIdleStatistics overtime :department-id="departmentId" :keyword="appliedKeyword" :sender-id="senderId" /></el-tab-pane>
    <el-tab-pane :label="directory.can_supervise?'全部报告沟通':'报告沟通'" name="communications" lazy><ReportCommunicationInbox /></el-tab-pane>
      </template>
    <el-tab-pane v-if="directory.can_statistics" name="statistics">
      <template #label>
        工作日缺报统计
        <strong v-if="missingCount" class="missing-count" :title="missingCount+' 人符合缺报条件'"
          @click="alertPanel?.showPeople()">{{ missingCount }}</strong>
      </template>
      <ReportMissingAlerts ref="alertPanel" :enabled="pageActive" :selected="active==='statistics'"
        :department-id="departmentId" :keyword="appliedKeyword" :sender-id="senderId" @count="missingCount=$event" />
      <ReportStatistics v-if="statisticsLoaded" :department-id="departmentId" :keyword="appliedKeyword" :sender-id="senderId" />
    </el-tab-pane></el-tabs>
    <WorkReportHelp v-if="helpVisible" v-model="helpVisible" />
    <ReportReviewWindow v-for="(identity,index) in windows" :key="identity.id" :identity="identity" :index="index" :parallel="parallel" @close="windows=windows.filter(row=>row.id!==identity.id)" />
  </section>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,defineAsyncComponent,onBeforeUnmount,onMounted,reactive,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {getReceivedReports,getReportReviewDirectory} from '@/api/tasks'
import {durationLabel} from '@/utils/workReportForm'
import {receivedReportDatePresets,receivedReportDateRange,defaultReceivedReportDateRange} from '@/utils/taskDateRanges'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {subscribe} from '@/utils/realtimeSocket'

import ReportReviewWindow from './ReportReviewWindow.vue'
import ReportCommunicationInbox from './ReportCommunicationInbox.vue'
import ReportStatistics from './ReportStatistics.vue'
import ReportMissingAlerts from './ReportMissingAlerts.vue'
import ReportIdleStatistics from './ReportIdleStatistics.vue'
import ReportDinnerStatistics from './ReportDinnerStatistics.vue'
import ReportCategoryAudit from './ReportCategoryAudit.vue'
const WorkReportHelp=defineAsyncComponent(()=>import('./WorkReportHelp.vue'))
const props=defineProps({pageActive:{type:Boolean,default:true},statisticsOnly:Boolean})
const helpVisible=ref(false)
const missingCount=ref(0),alertPanel=ref(null),statisticsLoaded=ref(false)
const contentKeyword=ref(''),appliedContentKeyword=ref('')
useFilterSession("views/schedule/components/ReceivedWorkReports.vue", { contentKeyword })

const directory=reactive({people:[],departments:[],can_statistics:false,can_supervise:false})
const route=useRoute()
const rows=ref([]),senderId=ref(''),departmentId=ref(''),keyword=ref(''),appliedKeyword=ref(''),dates=ref(defaultReceivedReportDateRange()),page=ref(1),total=ref(0),loading=ref(false),error=ref(''),active=ref('reports'),selectedRows=ref([]),windows=ref([]),parallel=ref(false)
useFilterSession("views/schedule/components/ReceivedWorkReports.vue", { senderId, departmentId, keyword, appliedKeyword, page })


let controller,sequence=0,timer
const pageSize=ref(20)
useFilterSession("views/schedule/components/ReceivedWorkReports.vue", { pageSize })

const idleOverLimitCount=ref(0),idleOnly=ref(false)
let previousPage=1
if (props.statisticsOnly) active.value = 'statistics'
watch(active, value => { if (value === 'statistics') statisticsLoaded.value = true }, { immediate: true })
watch(()=>route?.query.reportFeedbackId,id=>{if(id && !props.statisticsOnly)active.value='communications'},{immediate:true})
const activeDatePreset=computed(()=>receivedReportDatePresets.find(preset=>JSON.stringify(receivedReportDateRange(preset.key))===JSON.stringify(dates.value||[]))?.key)
function chooseDatePreset(key){dates.value=receivedReportDateRange(key);query()}
const departmentSelections=new Map()
const departmentGroups=computed(()=>{
  const groups=new Map()
  for(const row of rows.value){
    const name=row.department_name||'未分配部门'
    if(!groups.has(name))groups.set(name,{name,rows:[]})
    groups.get(name).rows.push(row)
  }
  return [...groups.values()]
})
function selectDepartmentRows(name,selection){
  if(loading.value)return
  departmentSelections.set(name,selection)
  selectedRows.value=[...departmentSelections.values()].flat()
}
function changeReportDates(){query()}
function params(){return {content_keyword:appliedContentKeyword.value||undefined,sender_id:senderId.value||undefined,department_id:departmentId.value||undefined,keyword:appliedKeyword.value||undefined,date_from:dates.value?.[0],date_to:dates.value?.[1],page:page.value,page_size:pageSize.value}}
let lastLoadedAt=0,needsRefresh=true,refreshTimer
const pageVisible=()=>!props.statisticsOnly&&props.pageActive&&active.value==='reports'&&!document.hidden
function openIdle(row){open(row,{target:{kind:'idle'}})}
function toggleIdleReports(){
  if(idleOnly.value){
    idleOnly.value=false
    page.value=previousPage
    return load()
  }
  if(idleOverLimitCount.value===1){
    const row=rows.value.find(item=>item.idle_minutes>60)
    if(row)return openIdle(row)
  }
  return load('idle')
}
async function load(mode){
  needsRefresh=true
  if(!pageVisible())return
  controller?.abort()
  controller=new AbortController()
  const current=++sequence
  loading.value=true
  error.value=''
  try{
    const filters=params()
    if(mode==='idle')filters.page=1
    if(mode==='idle'||idleOnly.value)filters.idle_over_limit_only=true
    const result=await getReceivedReports(filters,{signal:controller.signal})
    if(current!==sequence)return
    if(mode==='idle'){
      if(result.total===1){
        needsRefresh=false
        return openIdle(result.items[0])
      }
      if(!result.total)return load()
      previousPage=page.value
      idleOnly.value=true
      page.value=1
    }
    selectedRows.value=[]
    departmentSelections.clear()
    rows.value=result.items
    total.value=result.total
    idleOverLimitCount.value=result.idle_over_limit_count||0
    lastLoadedAt=Date.now()
    needsRefresh=false
  }catch(e){
    if(current===sequence&&e.code!=='ERR_CANCELED'){
      if(mode!=='idle'){
        rows.value=[]
        selectedRows.value=[]
        departmentSelections.clear()
        total.value=0
        idleOverLimitCount.value=0
      }
      error.value=e.detail||'读取报告失败'
    }
  }finally{if(current===sequence)loading.value=false}
}
function queueRefresh(){needsRefresh=true;clearTimeout(refreshTimer);if(pageVisible())refreshTimer=setTimeout(load,400)}
function resumeRefresh(){if(pageVisible()&&(needsRefresh||Date.now()-lastLoadedAt>30000)&&!loading.value)void load()}
watch(()=>props.pageActive&&active.value==='reports',visible=>{if(visible)resumeRefresh();else{clearTimeout(refreshTimer);if(loading.value){needsRefresh=true;sequence++;controller?.abort();loading.value=false}}})
function query(){idleOnly.value=false;clearTimeout(timer);appliedKeyword.value=keyword.value.trim();appliedContentKeyword.value=contentKeyword.value.trim();page.value=1;load()}
watch([keyword,contentKeyword],(values,previous)=>{clearTimeout(timer);if(values.some((value,index)=>!value.trim()&&previous[index]?.trim()))query();else timer=setTimeout(query,400)})
function reset(){contentKeyword.value='';senderId.value='';departmentId.value='';keyword.value='';dates.value=defaultReceivedReportDateRange();query()}
function open(row,match){const target=(match||row.search_matches?.[0])?.target;const existing=windows.value.find(item=>item.id===row.id);const focus={target,request:Date.now()};if(existing)existing.searchFocus=focus;else windows.value.push({...row,searchFocus:focus})}
onMounted(async()=>{window.addEventListener('work-report-lunch-changed',queueRefresh);window.addEventListener('focus',resumeRefresh);document.addEventListener('visibilitychange',resumeRefresh);load();try{Object.assign(directory,await getReportReviewDirectory())}catch{directory.people=[]}})
const stopUpdates=subscribe('daily_report_updated',queueRefresh)
onBeforeUnmount(()=>{window.removeEventListener('work-report-lunch-changed',queueRefresh);window.removeEventListener('focus',resumeRefresh);document.removeEventListener('visibilitychange',resumeRefresh);stopUpdates();sequence++;controller?.abort();clearTimeout(timer);clearTimeout(refreshTimer)})
</script>
<style scoped>.received-reports{display:flex;flex-direction:column;gap:14px}.filters,.report-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.filters>.el-input{width:280px}.filters>.el-select{width:180px}.report-actions{margin-left:auto;justify-content:flex-end;max-width:100%}.report-actions :deep(.el-date-editor){flex:0 1 280px;min-width:0;max-width:100%}.report-detail{max-height:560px;min-height:80px;overflow-y:auto}.received-reports :deep(.el-pagination){margin-top:14px}</style>

<style scoped>
.missing-count{margin-left:6px;color:#dc2626;font-size:16px;font-weight:700}
.report-content-search{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.report-content-search>.el-input{flex:1 1 240px;max-width:620px;min-width:min(240px,100%)}.report-content-search>.el-button+.el-button{margin-left:0}
@media(max-width:480px){.report-content-search>.el-input{flex-basis:100%}}
.report-date-shortcuts{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px}.report-date-shortcuts .el-button+.el-button{margin-left:0}
.report-department-group{margin-bottom:20px}.department-group-heading{display:flex;align-items:center;gap:14px;padding:12px 14px;background:#f1f5f9;border:1px solid #dbe3ed;border-bottom:0;border-radius:6px 6px 0 0}.department-group-heading strong{font-size:16px;color:#1e293b}.department-group-heading span,.department-group-note{font-size:13px;color:#64748b}.department-group-note{margin:0 0 12px}
.idle-danger{color:#b91c1c;font-weight:700}.report-daily-flags{display:flex;gap:6px;flex-wrap:wrap}.report-idle-warning{display:block;width:100%;border:0;background:none;padding:0;margin-bottom:12px;text-align:left;cursor:pointer}
.report-idle-warning span{margin-left:10px;text-decoration:underline;text-underline-offset:3px}
.report-idle-warning:hover{filter:brightness(.97)}
.report-idle-warning:disabled{cursor:wait}.lunch-work-tag{--el-tag-text-color:#1d4ed8;--el-tag-bg-color:#eff6ff;--el-tag-border-color:#bfdbfe}
</style>

<style scoped>
.received-reports .report-subtabs :deep(> .el-tabs__header){background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:16px;padding:0 10px}
.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__item){height:38px;color:#64748b;background:transparent;font-weight:400}
.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__item:hover),.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__item.is-active){color:#2563eb;background:transparent}
.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__item.is-active){font-weight:600}
.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__active-bar){background:#2563eb;height:3px}
.received-reports .report-subtabs :deep(> .el-tabs__header .el-tabs__nav-wrap::after){display:none}
</style>

<style scoped>.report-search-matches{padding:12px 20px;max-height:320px;overflow:auto;background:#f8fafc}.report-search-matches>strong{display:block;margin-bottom:8px}.report-search-matches>button{display:block;width:100%;border:0;background:transparent;text-align:left;padding:7px 0;color:#334155;white-space:pre-wrap;overflow-wrap:anywhere;cursor:pointer}.report-search-matches>button:hover{color:#2563eb;background:#eff6ff}.report-search-matches>button>span{font-weight:600}</style>
