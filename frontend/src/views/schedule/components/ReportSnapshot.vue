<template>
  <section ref="snapshotRoot" class="report-snapshot">
    <ReportDailyNotices :idle-minutes="report.idle_minutes" :items="report.items || []" />
    <el-descriptions data-search-section="summary" :column="2" border size="small"><el-descriptions-item label="姓名">{{report.user_name||'-'}}</el-descriptions-item><el-descriptions-item label="报告日期">{{report.report_date||'-'}}</el-descriptions-item><el-descriptions-item label="班次"><span>{{report.shift?.label || '未安排'}}</span><span v-if="report.shift?.periods?.length"> · {{report.shift.periods.join(' / ')}}</span></el-descriptions-item><el-descriptions-item label="总计时间">{{durationLabel(totalMinutes)}}</el-descriptions-item><el-descriptions-item label="上班打卡时间"><template v-if="report.clock_sessions?.length"><div v-for="(session,index) in report.clock_sessions" :key="index">{{report.clock_sessions.length>1?`第${index+1}段：`:''}}{{formatBusinessDateTime(session.check_in)}}</div></template><span v-else>{{report.clock_sessions==null?'打卡记录暂不可用':'未打卡'}}</span></el-descriptions-item><el-descriptions-item label="下班打卡时间"><template v-if="report.clock_sessions?.length"><div v-for="(session,index) in report.clock_sessions" :key="index">{{report.clock_sessions.length>1?`第${index+1}段：`:''}}{{session.check_out?formatBusinessDateTime(session.check_out):'未下班打卡'}}</div></template><span v-else>{{report.clock_sessions==null?'打卡记录暂不可用':'未打卡'}}</span></el-descriptions-item><el-descriptions-item label="提交时间">{{formatBusinessDateTime(report.finalized_at)}}</el-descriptions-item><el-descriptions-item label="补充说明" :span="2"><ScreenshotText :text="report.supplemental_note || '-'" /></el-descriptions-item></el-descriptions>
    <el-collapse v-model="expandedSections" v-if="!hideUnfinished&&filteredUnfinished.length" class="snapshot-unfinished"><el-collapse-item :title="`未完成任务（${filteredUnfinished.length}项）`" name="unfinished"><DailyReportEditor unfinished :rows="filteredUnfinished" :editable="false" /></el-collapse-item></el-collapse>
    <div :key="report.id || report.report_date" class="snapshot-meal-leave">
      <details data-search-section="dinner">
        <summary>晚餐 · {{ report.dinner == null ? '未记录' : report.dinner.eaten ? '已用晚餐' : '未用晚餐' }}</summary>
        <ReportDinner :model-value="report.dinner" />
      </details>
      <details data-search-section="work_time_leave">
        <summary>工作时间请假 · {{ report.work_time_leave?.enabled ? '有' : '无' }}</summary>
        <ReportWorkTimeLeave :model-value="report.work_time_leave" />
      </details>
      <details v-if="report.idle_minutes!=null" data-search-section="idle">
        <summary>休息时间 · {{ report.idle_minutes }} 分钟</summary>
        <ReportIdleTime :minutes="report.idle_minutes" :confirmed="report.idle_declaration_confirmed" :declaration-text="report.idle_declaration_text||''" />
      </details>
    </div>
    <div class="snapshot-filter">
      <el-input v-model="projectFilter" placeholder="搜索本报告全部内容，空格分隔关键词" aria-label="搜索本报告全部内容" clearable @keyup.enter="applyContentSearch" />
      <el-button @click="applyContentSearch">查询</el-button>
      <el-button @click="resetContentSearch">重置</el-button>
      <el-checkbox v-model="onlyLunch">仅看中午加班</el-checkbox>
      <div class="work-totals" aria-label="整份报告任务统计">
        <template v-for="group in workTotals" :key="group.label">
          <ReportItemLink v-if="group.records.length" kind="task" :row="group.records[0].item"
            :records="group.records" :text="group.label+' · '+group.records.length+' 项 · '+durationLabel(group.minutes)"
            :detail-title="group.label+'任务详情'" />
          <span v-else>{{group.label}} · 0 项 · 0分钟</span>
        </template>
      </div>
    </div>
    <div class="report-type-actions">
      <el-button :type="sortByType?'primary':'default'" @click="sortByType=!sortByType">{{sortByType?'恢复原顺序':'按任务类型排序'}}</el-button>
      <template v-if="!sortByType && visibleItems.length">
        <el-button :disabled="visibleItems.every(row=>expanded.has(row.key))" @click="expandAll">全部展开</el-button>
        <el-button :disabled="!visibleItems.some(row=>expanded.has(row.key))" @click="expanded.clear()">全部收起</el-button>
      </template>
    </div>
    <section v-if="sortByType" class="report-type-summary">
      <p>项目工作优先显示。点击“项目 / 任务”中的名称可查看任务详情，恢复原顺序后可逐项反馈。多选任务在各分类分别计时，报告总计不重复。</p>
      <div v-if="multipleCount" class="multiple-notice">
        共 {{ report.items.length }} 项任务，其中 {{ multipleCount }} 项同时勾选了多个分类。同一序号代表同一项任务，总耗时只计一次。
      </div>
      <section v-for="(group,groupIndex) in typeSummary" :key="group.type" class="report-type-group">
        <header><strong>{{categoryNumber(groupIndex+1)}}、{{group.label}}</strong><strong>累计 {{durationLabel(group.minutes)}}</strong></header>
        <section v-for="child in group.children" :key="child.type" class="report-type-subgroup">
          <header><strong>二级分类：{{child.label}}</strong><span>累计 {{durationLabel(child.minutes)}}</span></header>
          <el-table v-if="child.grandchildren?.length" :data="child.grandchildren" border size="small"><el-table-column prop="label" label="三级分类" min-width="160" /><el-table-column label="四／五级分类累计" min-width="220"><template #default="{row}"><span v-for="leaf in row.fourth_children||[]" :key="leaf.type" style="display:block">{{leaf.label}}：{{durationLabel(leaf.minutes)}}<span v-for="platform in leaf.fifth_children||[]" :key="platform.type" style="display:block;padding-left:12px">{{platform.label}}：{{durationLabel(platform.minutes)}}</span></span></template></el-table-column><el-table-column label="累计时间" min-width="130"><template #default="{row}">{{durationLabel(row.minutes)}}</template></el-table-column></el-table>
          <el-table :data="child.tasks" border size="small">
            <el-table-column prop="numbers" label="序号" width="68" align="center" />
            <el-table-column label="项目 / 任务" min-width="160">
              <template #default="{row}">
                <ReportItemLink kind="task" :row="row.records[0].item" :records="row.records" :text="row.name" />
              </template>
            </el-table-column>
            <el-table-column label="具体任务" min-width="220">
              <template #default="{row}">
                <ScreenshotText :text="row.content||'-'" />
                <details v-for="record in row.multiple" :key="record.number" class="multiple-detail">
                  <summary>第 {{record.number}} 项同时勾选了 {{record.categories.length}} 个分类</summary>
                  <div v-for="name in record.categories" :key="name">{{name}}</div>
                </details>
              </template>
            </el-table-column>
            <el-table-column prop="count" label="记录数" width="85" />
            <el-table-column label="累计时间" min-width="130"><template #default="{row}">{{durationLabel(row.minutes)}}</template></el-table-column>
          </el-table>
        </section>
      </section>
    </section>
    <template v-else>
    <article v-for="{item,index,key} in visibleItems" :key="key" :data-search-item-index="index" :data-search-item-id="item.id" :class="{'is-child':item.display_metadata?.parent_item_key}">
      <small v-if="['consultation_handoff','technical_development'].includes(item.display_metadata?.source)">{{item.display_metadata.source==='technical_development'?'开发任务':'新咨询对接'}} · 添加时间：{{formatBusinessDateTime(item.display_metadata.added_at)}}</small>
      <header>
        <el-tag v-if="item.display_metadata?.lunch_overtime" type="warning">中午加班 {{item.display_metadata.lunch_start}}–{{item.display_metadata.lunch_end}}</el-tag>
        <strong>{{outline[index]}} {{item.display_metadata?.parent_item_key?'└ 二级工作':'·'}} {{item.task_name||item.task_type}}</strong>
        <el-button link type="primary" :aria-expanded="expanded.has(key)" @click="toggleItem(key)">{{expanded.has(key)?'收起':'展开'}}详情</el-button>
        <el-button v-if="feedback" link type="primary" @click="$emit('feedback',item.display_metadata?._feedback_key||item.id)">反馈此项</el-button>
      </header>
      <template v-if="expanded.has(key)">
      <p v-if="item.display_metadata?.lunch_overtime">已声明中午确实加班，且未顺延下午上班时间。</p><el-descriptions :column="2" border size="small"><el-descriptions-item label="工作类型" :span="2">{{reportDisplayTypes(item).map(value=>value.replaceAll('::',' / ')).join('、')}}</el-descriptions-item><el-descriptions-item label="订单号"><ReportItemLink v-if="item.display_metadata?.order_no" :row="item" kind="project" :text="item.display_metadata.order_no" /><span v-else>-</span></el-descriptions-item><el-descriptions-item label="项目名称"><ReportItemLink v-if="item.task_name" :row="item" kind="task" :text="item.task_name" /><span v-else>-</span></el-descriptions-item><el-descriptions-item label="客户名" :span="2">{{reportClientName(item)||'-'}}</el-descriptions-item><el-descriptions-item label="具体任务" :span="2"><ScreenshotText v-if="screenshotIds(item.progress_content).length" :text="item.progress_content" /><ReportItemLink v-else-if="item.progress_content" :row="item" kind="task" :text="item.progress_content" /><span v-else>-</span></el-descriptions-item><el-descriptions-item label="工作量">{{item.display_metadata?.quantity??'-'}} {{item.display_metadata?.quantity_unit==='其他'?item.display_metadata?.quantity_unit_other:item.display_metadata?.quantity_unit}}</el-descriptions-item><el-descriptions-item label="耗时">{{durationLabel(item.duration_minutes)}}</el-descriptions-item><el-descriptions-item v-if="item.result_content" label="工作成果" :span="2"><ScreenshotText :text="item.result_content" /></el-descriptions-item></el-descriptions>
      </template>
    </article>
    </template>
  </section>
</template>
<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const resetRememberedFilters = useFilterSessionReset("views/schedule/components/ReportSnapshot.vue")


import {reportClientName} from '@/utils/workReportForm'
import { screenshotIds } from '@/utils/screenshotReferences'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import DailyReportEditor from './DailyReportEditor.vue'
import ReportItemLink from './ReportItemLink.vue'
import ReportIdleTime from './ReportIdleTime.vue'
import ReportDinner from './ReportDinner.vue'
import ReportWorkTimeLeave from './ReportWorkTimeLeave.vue'
import ReportDailyNotices from './ReportDailyNotices.vue'
import {durationLabel} from '@/utils/workReportForm'
import {categoryNumber,summarizeReportTypes,reportWorkTotals,reportDisplayTypes} from '@/utils/workReportTypeSummary'
import {computed,ref,watch,onBeforeUnmount,nextTick} from 'vue'
import {matchesReportContent,reportSummarySearchText} from '@/utils/workReportContentSearch'
import {reportOutline} from '@/utils/workReportHierarchy'
import {revealFormTarget,scrollFormTarget} from '@/utils/formNavigation'
const snapshotRoot=ref(),expandedSections=ref([])
const props=defineProps({report:{type:Object,required:true},feedback:Boolean,hideUnfinished:Boolean})
const totalMinutes=computed(()=>(props.report.items||[]).reduce((sum,item)=>sum+(Number(item.duration_minutes)||0),0))
const sortByType=ref(false)
const workTotals=computed(()=>reportWorkTotals(props.report.items||[]))
const typeSummary=computed(()=>summarizeReportTypes(props.report.items||[]))
const multipleCount=computed(()=>{
  const numbers=new Set()
  for(const group of typeSummary.value) for(const child of group.children) {
    for(const task of child.tasks) for(const record of task.multiple) numbers.add(record.number)
  }
  return numbers.size
})
const projectFilter=ref(''),appliedFilter=ref(''),onlyLunch=ref(false);
useFilterSession("views/schedule/components/ReportSnapshot.vue", { projectFilter, appliedFilter, onlyLunch })
let timer
watch(projectFilter,value=>{clearTimeout(timer);if(!value)appliedFilter.value='';else timer=setTimeout(()=>{appliedFilter.value=value},400)})
onBeforeUnmount(()=>clearTimeout(timer))
function applyContentSearch(){clearTimeout(timer);sortByType.value=false;appliedFilter.value=projectFilter.value;if(filtering.value)expandAll()}
watch([projectFilter,onlyLunch],()=>{sortByType.value=false})
function resetContentSearch(){clearTimeout(timer);resetRememberedFilters(['projectFilter','appliedFilter','onlyLunch']);projectFilter.value='';appliedFilter.value='';onlyLunch.value=false}
const reportSearchContext=computed(()=>reportSummarySearchText(props.report))
const matchesItem=item=>(!onlyLunch.value||item.display_metadata?.lunch_overtime)&&matchesReportContent(item,appliedFilter.value,reportSearchContext.value)
const items=computed(()=>(props.report.items||[]).map((item,index)=>({
  item,index,key:item.display_metadata?._feedback_key||item.id||index
})))
const visibleItems=computed(()=>items.value.filter(({item})=>matchesItem(item)))
const filtering=computed(()=>Boolean(appliedFilter.value.trim()||onlyLunch.value))
const manualOpen=ref(new Set()),searchOpen=ref(new Set())
const expanded=computed(()=>filtering.value?searchOpen.value:manualOpen.value)
function toggleItem(key){
  if(!expanded.value.delete(key))expanded.value.add(key)
}
function expandAll(){
  for(const {key} of visibleItems.value)expanded.value.add(key)
}
watch(()=>props.report.id||props.report.report_date,()=>manualOpen.value.clear(),{flush:'sync'})
watch([visibleItems,appliedFilter,onlyLunch],()=>{
  searchOpen.value.clear()
  if(filtering.value)expandAll()
},{immediate:true})
const filteredUnfinished=computed(()=>(props.report.unfinished_tasks||[]).filter(item=>matchesItem(item)))
watch(appliedFilter,value=>{if(value&&filteredUnfinished.value.length&&!expandedSections.value.includes('unfinished'))expandedSections.value.push('unfinished')})
const outline=computed(()=>reportOutline(props.report.items||[]))
async function focusSearchTarget(target){
 if(!target)return
 if(target.kind==='item'){
  sortByType.value=false
  const row=(target.item_id && items.value.find(({item})=>item.id===target.item_id))||items.value[Number(target.index)||0]
  if(row)manualOpen.value.add(row.key)
 }
 clearTimeout(timer);projectFilter.value='';appliedFilter.value='';onlyLunch.value=false
 if(target.kind==='unfinished')expandedSections.value=['unfinished']
 await nextTick()
 const root=snapshotRoot.value;if(!root)return
 let element
 if(target.kind==='item')element=[...root.querySelectorAll('[data-search-item-id]')].find(node=>node.dataset.searchItemId===target.item_id)||root.querySelector(`[data-search-item-index="${Number(target.index)||0}"]`)
 else if(target.kind==='unfinished')element=root.querySelector(`.snapshot-unfinished [data-report-row="${Number(target.index)||0}"]`)
 else element=root.querySelector(`[data-search-section="${['summary','dinner','idle','work_time_leave'].includes(target.kind)?target.kind:'summary'}"]`)
 if(element?.tagName==='DETAILS')element.open=true
 if(element){await revealFormTarget(element);scrollFormTarget(element,root);element.classList.add('search-focus');setTimeout(()=>element.classList.remove('search-focus'),4000)}
}
defineExpose({focusSearchTarget})
defineEmits(['feedback'])
</script>
<style scoped>
.report-snapshot :deep(.el-descriptions__table){display:block;width:100%;border-right:1px solid var(--el-border-color-lighter);border-bottom:1px solid var(--el-border-color-lighter)}
.multiple-notice{background:#fff7ed;color:#92400e;padding:8px 12px;border-radius:4px;font-size:13px;white-space:normal}
.multiple-detail{margin-top:4px;line-height:1.6}
.multiple-detail summary{cursor:pointer;color:#92400e;font-weight:600}
.multiple-detail div{padding-left:14px}
.work-totals{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;font-size:14px;color:#64748b}
.work-totals :deep(.report-item-link){font-weight:600}
.report-snapshot article>header strong{flex:1;min-width:0}
.report-type-actions{display:flex;flex-wrap:wrap;gap:8px}
.report-type-actions .el-button+.el-button{margin-left:0}
.report-snapshot :deep(.el-descriptions__table>tbody){display:block;width:100%}
.report-snapshot :deep(.el-descriptions__table>tbody>tr){display:grid;grid-template-columns:16% 34% 16% 34%;width:100%}
.report-snapshot :deep(.el-descriptions__cell){box-sizing:border-box;min-width:0;width:auto!important;border:0;border-top:1px solid var(--el-border-color-lighter);border-left:1px solid var(--el-border-color-lighter);overflow-wrap:anywhere}
.report-snapshot :deep(.el-descriptions__content[colspan="3"]){grid-column:span 3}
.report-snapshot :deep(.el-descriptions__content .el-button){max-width:100%;height:auto;white-space:normal;text-align:left;overflow-wrap:anywhere}
.report-snapshot :deep(.el-descriptions__content .el-button>span){min-width:0;white-space:normal;overflow-wrap:anywhere}
@media(max-width:600px){.report-snapshot :deep(.el-descriptions__table>tbody>tr){grid-template-columns:100px minmax(0,1fr)}.report-snapshot :deep(.el-descriptions__content[colspan="3"]){grid-column:span 1}}
</style>
<style scoped>.report-type-actions{margin-top:12px}.report-type-summary>p{font-size:13px;color:#64748b;line-height:1.6;white-space:normal}.report-type-group{margin-top:16px}.report-type-group>header{padding:10px 12px;background:#f1f5f9;border-radius:4px;flex-wrap:wrap}.report-type-subgroup{margin:12px 0 0 16px}.report-type-subgroup>header{flex-wrap:wrap;font-size:14px}.report-type-group :deep(.el-table .cell){white-space:normal;overflow-wrap:anywhere}@media(max-width:600px){.report-type-subgroup{margin-left:0}}</style>
<style scoped>.report-snapshot{white-space:pre-wrap;overflow-wrap:anywhere}.report-snapshot article{margin-top:16px}.report-snapshot header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:6px}.report-snapshot :deep(.el-descriptions__cell){word-break:break-word}</style>
<style scoped>.report-snapshot article.is-child>header{border-left:4px solid #409eff;padding:8px 10px;background:#eff6ff}</style>

<style scoped>.snapshot-filter{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-top:12px}.snapshot-filter .el-input{width:260px}</style>

<style scoped>.report-snapshot :deep(.search-focus){outline:2px solid #3b82f6;outline-offset:3px;background:#eff6ff;transition:background .2s}</style>

<style scoped>
.snapshot-meal-leave{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:8px;margin:12px 0;align-items:start}
.snapshot-meal-leave details{border:1px solid #e2e8f0;border-radius:6px;min-width:0}
.snapshot-meal-leave summary{cursor:pointer;padding:9px 12px;font-size:14px;font-weight:600;color:#475569}
.snapshot-meal-leave details[open]{grid-column:1/-1;padding:0 12px 12px}
.snapshot-meal-leave details[open] summary{padding-inline:0}
</style>
