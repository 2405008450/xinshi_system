<template>
  <div ref="panelRoot" class="daily-report-panel" data-auto-draft="off">
    <div class="report-identity">
      <div class="report-date" :class="{ 'is-non-today': isNonTodayReport }"><span>日期</span><el-button :disabled="saving||loading" @click="changeDate(shiftReportDate(reportDate,-1))">前一日</el-button><el-date-picker :model-value="reportDate" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD" :clearable="false" :disabled="saving||loading" aria-label="工作报告日期" @update:model-value="changeDate" /><strong>{{reportWeekday(reportDate)}}</strong><el-button :disabled="saving||loading" @click="changeDate(shiftReportDate(reportDate,1))">后一日</el-button><el-button :disabled="saving||loading" @click="changeDate(reportBusinessDate())">今天</el-button><el-tag v-if="isNonTodayReport" type="warning" effect="dark" size="small">非今日</el-tag></div>
      <div>姓名：<strong>{{editorContext.user_name||report.user_name||'-'}}</strong></div><div class="report-departments">部门：<el-tag v-for="name in editorContext.departments" :key="name" effect="plain">{{name}}</el-tag><span v-if="!editorContext.departments.length">未设置部门</span></div>
    </div>
    <div class="report-toolbar">
      <div class="toolbar-primary">
        <div class="toolbar-status">
          <ReportSubmissionStatus :report="report" />
          <el-popover title="填写说明" v-if="editable" trigger="click" placement="bottom-start" width="min(380px, calc(100vw - 32px))" persistent>
            <template #reference><el-button link type="primary" size="small">填写说明</el-button></template>
            <div class="report-writing-guide">
              <div>直接填写单元格，按 Tab 切换。重复订单归入二级，系统记录为灰底只读。</div>
              <div>报告归属所选日期，保存与提交时间另行记录。</div>
              <div class="report-autosave-state" role="status">{{autosaveLabel}}</div>
            </div>
          </el-popover>
          <el-tag v-if="dirtyCount" size="small" :type="reportCloud.state==='synced'?'success':'warning'">{{reportCloud.state==='synced'?'草稿已自动保存':'编辑内容待同步'}}</el-tag>
        </div>
      </div>
      <div class="toolbar-actions">
        <el-button size="small" @click="openHelp('help')">帮助</el-button>
        <el-button size="small" @click="openHelp('settings')">设置</el-button>
        <el-button size="small" :disabled="loading||saving||copying" @click="openCopyPicker">复制工作报告至今日</el-button>
        <el-button v-if="editable&&!amending" size="small" :loading="loading" @click="loadReport(true)">重新汇总</el-button>
        <Teleport :to="footerTarget || 'body'" :disabled="!footerTarget">
          <el-button v-if="editable" size="small" :type="draftOnly?'primary':'success'" :color="draftOnly?'#334155':undefined" :title="amending?'工作报告首次提交后，仅可再修改并提交一次。':undefined" :loading="saving || validating" @click="save(!draftOnly)">{{draftOnly?'保存':amending?'提交修改':'提交报告'}}</el-button>
        </Teleport>
        <el-button v-if="report.can_amend&&!amending" size="small" type="warning" plain @click="amending=true">修改一次</el-button><el-button v-if="amending" size="small" :disabled="saving" @click="cancelAmendment">取消本次修改</el-button>
        <el-button size="small" :disabled="report.status !== 'finalized'" :loading="exporting" @click="downloadReport">导出 Excel</el-button>
      </div>
    </div>

    <el-alert v-if="loadedDate === reportDate && report.makeupMessage" :title="report.makeupMessage"
      :type="report.makeupExpired ? 'error' : 'warning'" show-icon :closable="false" />
    <el-alert v-if="isNonTodayReport" type="warning" show-icon :closable="false" class="non-today-alert">
      <template #title>
        <div class="non-today-alert__content">
          <span>当前正在{{ editable ? '填写/修改' : '查看' }} <strong>{{ reportDate }}</strong>（非今日）的工作报告，系统当前日期为 <strong>{{ reportBusinessDate() }}</strong>。请确认无误后再继续操作。</span>
          <div class="non-today-alert__actions">
            <el-button size="small" type="primary" :disabled="saving || loading" @click="changeDate(reportBusinessDate())">切回今日</el-button>
            <el-button v-if="report.items?.length" size="small" :disabled="saving || loading || copying" :loading="copying" @click="copyToToday(reportDate)">将当前内容复制到今日</el-button>
          </div>
        </div>
      </template>
    </el-alert>
    <CollapsibleHint v-if="amending"><el-alert  title="工作报告首次提交后，仅可再修改并提交一次。请核对本次修改内容后再提交。" type="info" :closable="false" /></CollapsibleHint>
    <el-alert v-if="localDraftError||reportCloud.error" :title="localDraftError||reportCloud.error" type="warning" :closable="false" />
    <el-button v-if="editable && reportCloud.state==='conflict'" type="warning" :loading="saving" :disabled="loading" @click="handleConflictRecovery">处理草稿冲突</el-button>
    <el-button v-if="conflictBackup" link @click="downloadConflictBackup">下载冲突前备份</el-button>
    <el-alert v-if="submitNotice" :title="submitNotice" :type="submitNoticeType" show-icon :closable="false" class="report-submit-notice" />
    <ReportDailyNotices :idle-minutes="report.idle_minutes" :has-lunch-work="hasLunchWork" />
    <DailyReportEditor ref="sheetRef" :initial-row-count="3" :region-date="reportDate" :expanded-regions="expandedRegions" :region-status="regionStatus" :rows="report.items" :editable="editable && !saving" :loading="loading" :history="taskHistory" :categories="editorContext.work_categories" :common-types="editorContext.common_types||[]" @common-change="editorContext.common_types=$event" :layout-department="editorContext.is_layout_department" :task-presets="editorContext.layout_task_presets" :can-add-project-category="editorContext.can_add_project_category" :category-storage-ready="editorContext.category_storage_ready" @categories-change="Object.assign(editorContext,$event)" @dirty-change="onEditorChange" allow-copy-unfinished @copy-unfinished="copyUnfinished" @remember="rememberTask">
      <template #idle><ReportIdleTime ref="idleTimeRef" :report-date="reportDate" v-model:minutes="report.idle_minutes" v-model:confirmed="report.idle_declaration_confirmed" :declaration-text="report.idle_declaration_text||''" :editable="editable&&!saving" :before-open="validateTaskSheet" @change="confirmIdle" /></template>
      <template #work-time-leave><ReportWorkTimeLeave ref="workTimeLeaveRef" v-model="report.work_time_leave" :editable="editable&&!saving" @change="onIdleChange" /></template>
      <template #meal-record><div class="report-dinner-with-status"><ReportDinner ref="dinnerRef" v-model="report.dinner" :editable="editable&&!saving" @change="onIdleChange" /><div class="report-submission-corner"><ReportSubmissionStatus :report="report" /></div></div></template>
    </DailyReportEditor>

    <ReportRevisionHistory v-if="report.id" :report-id="report.id" :version="report.amendment_used" />
    <section v-if="report.id" class="report-feedback-section"><ReportFeedbackPanel :key="report.id" :report-id="report.id" /></section>
    <section class="supplement-section unfinished-section">
      <button type="button" class="supplement-trigger" :aria-expanded="unfinishedExpanded" @click="unfinishedExpanded=!unfinishedExpanded"><span class="supplement-trigger__title">未完成任务</span><span class="supplement-trigger__status">{{unfinishedCount}} 项</span><span class="supplement-trigger__hint">{{unfinishedExpanded?'收起':'点击展开'}}</span></button>
      <el-collapse-transition><div v-show="unfinishedExpanded" class="unfinished-content">
        <CollapsibleHint><p class="sheet-tip">可直接填写，或从上方工作任务复制后编辑。仅复制类型、订单号、项目名称、客户名和具体任务；预计耗时请重新选择。当前延续方式：<strong>{{unfinishedMode==='automatic'?'每日自动延续':'随复制工作报告带入'}}</strong><el-button link type="primary" size="small" @click="openHelp('settings')">修改设置</el-button></p></CollapsibleHint>
        <DailyReportEditor ref="unfinishedRef" unfinished :rows="report.unfinished_tasks" :editable="editable&&!saving" :categories="editorContext.work_categories" :common-types="editorContext.common_types||[]" @common-change="editorContext.common_types=$event" :can-add-project-category="editorContext.can_add_project_category" :category-storage-ready="editorContext.category_storage_ready" @categories-change="Object.assign(editorContext,$event)" @dirty-change="onUnfinishedChange" />
      </div></el-collapse-transition>
    </section>
    <section class="supplement-section">
      <button
        type="button"
        class="supplement-trigger"
        :aria-expanded="supplementExpanded"
        @click="supplementExpanded = !supplementExpanded"
      >
        <span class="supplement-trigger__title">补充说明</span>
        <span v-if="report.supplemental_note" class="supplement-trigger__status">已填写</span>
        <span class="supplement-trigger__hint">{{ supplementExpanded ? '收起' : '点击展开' }}</span>
        <el-icon class="supplement-trigger__arrow" :class="{ 'is-expanded': supplementExpanded }">
          <ArrowDown />
        </el-icon>
      </button>
      <el-collapse-transition>
        <AppForm v-show="supplementExpanded" label-position="top" class="supplement-form">
          <el-form-item>
            <el-input
              v-model="report.supplemental_note"
              allow-screenshots
              type="textarea"
              :rows="3"
              maxlength="10000"
              show-word-limit
              :disabled="!editable || saving"
              placeholder="可补充会议、沟通、异常情况或明日计划"
              @input="supplementDirty = true;onEditorChange(dirtyCount)"
            />
          </el-form-item>
        </AppForm>
      </el-collapse-transition>
    </section>

    <ReportCopyConflictDialog ref="copyConflictRef" />
    <WorkReportHelp v-if="helpVisible" v-model="helpVisible" :initial-tab="helpTab" />
    <DraggableFormDialog v-model="copyPickerVisible" title="复制工作报告至今日" width="min(520px, calc(100vw - 32px))" append-to-body>
      <CollapsibleHint><p>复制后将保留今日已填写的工作任务，并追加所选日期的任务，不会覆盖今日内容。复制内容仅供参考，必须按今日实际情况逐项修改、核对后再提交报告。</p></CollapsibleHint>
      <el-radio-group v-model="copySourceMode" aria-label="复制来源"><el-radio value="date">指定日期的工作报告</el-radio><el-radio value="current">当前界面的工作报告</el-radio></el-radio-group>
      <p v-if="copySourceMode==='current'">当前报告日期：{{reportDate}}。复制当前界面中的任务内容；今日报告不能重复复制到今日。</p>
      <el-date-picker v-else v-model="copySourceDate" type="date" value-format="YYYY-MM-DD" :clearable="false" aria-label="复制来源日期" />
      <template #footer><el-button :disabled="copying" @click="copyPickerVisible=false">取消</el-button><el-button type="primary" :loading="copying" :disabled="!effectiveCopyDate||effectiveCopyDate===copyToday()" @click="copyToToday(effectiveCopyDate)">复制至今日</el-button></template>
    </DraggableFormDialog>
  </div>
</template>

<script setup>
import ReportSubmissionStatus from './ReportSubmissionStatus.vue'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {copyToUnfinishedTask,normalizeUnfinishedTask,appendUnfinishedTasks} from '@/utils/unfinishedReportTasks'
import {idleDeclarationText} from '@/utils/workReportIdle'
import {readReportSettings,REPORT_SETTINGS_CHANGED,reportSettingsKey} from '@/utils/workReportSettings'
import ReportCopyConflictDialog from './ReportCopyConflictDialog.vue'
import {appendCopiedReportRows} from '@/utils/copyWorkReport'
import DailyReportEditor from './DailyReportEditor.vue'
import ReportIdleTime from './ReportIdleTime.vue'
import ReportDinner from './ReportDinner.vue'
import ReportWorkTimeLeave from './ReportWorkTimeLeave.vue'
const workTimeLeaveRef=ref(null)
const dinnerRef=ref(null)
import ReportDailyNotices from './ReportDailyNotices.vue'
import ReportFeedbackPanel from './ReportFeedbackPanel.vue'
import ReportRevisionHistory from './ReportRevisionHistory.vue'
import {subscribe} from '@/utils/realtimeSocket'
import {readCloudDraft,clearCloudDraft,queueCloudDraft,saveCloudDraft,recoverCloudDraft,cloudDraftStatus,cloudDraftRevision,acknowledgeCloudDraft} from '@/utils/cloudDrafts'
import {chooseDraft} from '@/utils/draftRecovery'
import {REPORT_DRAFT_CHANGED,draftContentEqual,mergeReportDrafts,normalizeReportDraft,reconcileReportDrafts} from '@/utils/workReportDraftSync'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import {createAutoDraftStore} from '@/utils/autoDraftStore'
import {isEmptyReportRow,mergeAnnotationOperationRows,newReportRow,reportBusinessDate,reportWeekday,shiftReportDate,requiresProjectIdentity,updateRowTypes} from '@/utils/workReportForm'
import { formatBusinessDateTimeMinute,businessDateTimeInputValue } from '@/utils/dateTime'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'
import { projectTypeNames } from '@/utils/projectIdentity'
import {conversationReportRow,technicalChatReportRow} from '@/utils/chatWorkReportPrefill'
import {
  getDailyReportEditorContext,
  getUnfinishedReportCarryover,
  amendDailyReport,
  exportDailyReport,
  finalizeDailyReport,
  previewDailyReport,
} from '@/api/tasks'


const WorkReportHelp=defineAsyncComponent(()=>import('./WorkReportHelp.vue'))
const helpVisible=ref(false),helpTab=ref('help')
function openHelp(tab='help'){helpTab.value=tab;helpVisible.value=true}
const props = defineProps({ reportDate: { type: String, required: true }, draftOnly: Boolean, initialFieldWork: Object, footerTarget: Object, annotationProject: Object, prefillRows:{type:Array,default:()=>[]} })
const emit = defineEmits(['status-change','update:report-date','annotation-project-applied','draft-saved'])
const draftSource = Symbol('work-report-panel')
let sharedDraftBase = null
const copyDraft = value => JSON.parse(JSON.stringify(value))
const loading = ref(false)
const saving = ref(false)
const validating = ref(false)
const submitNotice = ref('')
const submitNoticeType = ref('warning')
function submissionNotice(message,type='warning'){
  submitNotice.value=message
  submitNoticeType.value=type
  ElMessage({message,type,duration:type==='success'?4000:6000})
}
const exporting = ref(false)
const dirtyCount = ref(0)
const supplementDirty = ref(false)
const supplementExpanded = ref(false)
const unfinishedExpanded=ref(false),unfinishedRef=ref()
const unfinishedCount=computed(()=>(unfinishedRef.value?.getRows()??report.unfinished_tasks??[]).filter(row=>!isEmptyReportRow(row)).length)
const sheetRef = ref(null)
const hasLunchWork = ref(false)
const localDraftError=ref('')
const panelRoot=ref()
const conflictBackup=ref(null)
const reportCloud=computed(()=>cloudDraftStatus('work-report',props.reportDate))
let conflictSyncPending=false
watch(()=>reportCloud.value.state,state=>{if(state==='synced'&&conflictSyncPending){conflictSyncPending=false;submitNotice.value='草稿冲突已处理，合并内容已同步云端，请核对后再提交报告';submitNoticeType.value='success'}})
const autosaveLabel=computed(()=>localDraftError.value||reportCloud.value.error?'自动保存异常，请查看下方提示':reportCloud.value.state==='synced'?'草稿已同步云端':reportCloud.value.state==='saving'?'正在同步云端…':hasUnsavedChanges.value?'已在本机备份，等待同步云端':'自动保存已开启：停止编辑400毫秒后保存本机草稿，约3秒同步云端')
const idleTimeRef=ref()
const report = reactive({submission_count:0,submission_times:[],finalized_at:null,work_time_leave:{enabled:false,entries:[]},dinner:null,idle_minutes:null,idle_declaration_confirmed:false,idle_declaration_text:null, can_amend:false,amendment_used:false,user_name: '', id: null, status: 'draft', supplemental_note: '', items: [],unfinished_tasks:[] })
watch(() => report.items, items => { hasLunchWork.value = items.some(item => item.display_metadata?.lunch_overtime === true) }, { flush: 'sync' })


const amending=ref(false)
const loadedDate=ref('')
const isNonTodayReport = computed(() => Boolean(props.reportDate && props.reportDate !== reportBusinessDate()))
const editable = computed(() => !report.makeupExpired && (report.status !== 'finalized'||amending.value) && loadedDate.value===props.reportDate)
let makeupTimer
function setMakeupStatus(data) {
  clearTimeout(makeupTimer)
  report.makeupExpired = !!data.makeup_expired
  report.makeupMessage = data.makeup_message || ''
  if (data.makeup_deadline && !report.makeupExpired) {
    const remaining = Date.parse(data.makeup_deadline) - Date.now()
    makeupTimer = setTimeout(() => {
      report.makeupExpired = true
      report.makeupMessage = '已超过补填期限，该日工作报告仅可查看。'
    }, Math.max(0, remaining))
  }
}
onBeforeUnmount(() => clearTimeout(makeupTimer))
watch(() => reportCloud.value.error, message => {
  if (message?.includes('已超过补填期限') && loadedDate.value === props.reportDate) {
    setMakeupStatus({ makeup_expired: true, makeup_message: message })
  }
})
const hasUnsavedChanges = computed(() => dirtyCount.value > 0 || supplementDirty.value)

function applyReport(data) {
  setMakeupStatus(data)
  sharedDraftBase=null
  amending.value=false
  report.can_amend=!!data?.can_amend
  report.amendment_used=!!data?.amendment_used
  loadedDate.value=data?.report_date||props.reportDate
  report.user_name = data?.user_name || ''
  report.id = data?.id || null
  report.status = data?.status || 'draft'
  report.submission_count=data?.submission_count??(report.status==='finalized'?(data?.amendment_used?2:1):0)
  report.submission_times=data?.submission_times||[]
  report.finalized_at=data?.finalized_at||null
  report.dinner=data?.dinner?{...data.dinner}:null
  report.work_time_leave=data?.work_time_leave||{enabled:false,entries:[]}
  report.unfinished_carryover_applied=false
  report.unfinished_tasks=(data?.unfinished_tasks||[]).map(normalizeUnfinishedTask)
  report.supplemental_note = data?.supplemental_note || ''
  report.idle_minutes=data?.idle_minutes??null
  report.idle_declaration_confirmed=data?.idle_declaration_confirmed===true && (data.status==='finalized'||data.idle_declaration_text===idleDeclarationText)
  report.idle_declaration_text=data?.idle_declaration_text||null
  report.items = Array.isArray(data?.items) ? data.items.map(item => ({ ...item, duration_minutes: Number(item.duration_minutes || 0) })) : []
  dirtyCount.value = 0
  supplementDirty.value = false
  nextTick(()=>{dirtyCount.value=0;supplementDirty.value=false})
  emit('status-change', { date: props.reportDate, status: report.status, submission_count:report.submission_count,submission_times:report.submission_times,finalized_at:report.finalized_at })
}

function syncSheetRows() {
  if (sheetRef.value) report.items = sheetRef.value.getRows()
  if(unfinishedRef.value)report.unfinished_tasks=unfinishedRef.value.getRows()
}

let loadSequence=0,loadController
async function loadReport(refresh = false) {
  if (!props.reportDate) return
  if(refresh&&hasUnsavedChanges.value){try{await ElMessageBox.confirm('重新汇总会覆盖当前未保存修改，是否继续？','重新汇总',{type:'warning'})}catch{return}}
  const sequence=++loadSequence,date=props.reportDate
  try{conflictBackup.value=JSON.parse(localStorage.getItem(`work-report-conflict-backup:${owner}:${date}`)||'null')}catch{conflictBackup.value=null}
  loadController?.abort();loadController=new AbortController();loading.value=true
  try {
    const [data,cloud]=await Promise.all([previewDailyReport(date,refresh===true,{signal:loadController.signal}),readCloudDraft('work-report',date).catch(()=>null)])
    if(sequence!==loadSequence)return
    applyReport(data)
    let local
    try{local=JSON.parse(localStorage.getItem(draftKey(date))||'null')}catch{/* 保留损坏数据，不覆盖原始备份。 */}
    let draft=chooseDraft(local,cloud)
    if(draft?.report_date&&draft.report_date!==date)draft=null
    if(!draft&&!cloud?.revision&&!data.id&&!data.items?.length){
      // 兼容旧版通用草稿：仅在原日期且服务器无报告内容时带回，原草稿继续保留。
      const legacy=createAutoDraftStore({storage:localStorage,owner}).list().find(record=>record.route?.includes('/workbench')&&Array.isArray(record.data?.rows)&&record.data.rows.length&&record.data.rows.every(row=>row.source_type&&row.display_metadata)&&reportBusinessDate(new Date(record.time))===date)
      if(legacy)draft={items:legacy.data.rows,_savedAt:legacy.time}
    }
    const restoreAllowed=data.status!=='finalized'||(draft?.amending===true&&data.can_amend)
    if(draft&&restoreAllowed){
      if(draft.amending)amending.value=true
      report.items=Array.isArray(draft.items)?mergeAnnotationOperationRows(draft.items,report.items):report.items
      report.unfinished_carryover_applied=draft.unfinished_carryover_applied===true
      report.unfinished_tasks=(draft.unfinished_tasks||data.unfinished_tasks||[]).map(normalizeUnfinishedTask)
      report.dinner=draft.dinner??data.dinner??null
      report.work_time_leave=draft.work_time_leave??data.work_time_leave??{enabled:false,entries:[]}
      report.supplemental_note=draft.supplemental_note||''
      report.idle_minutes=draft.idle_minutes??null
      report.idle_declaration_confirmed=draft.idle_declaration_confirmed===true && draft.idle_declaration_text===idleDeclarationText
      report.idle_declaration_text=draft.idle_declaration_text||null
      await nextTick();dirtyCount.value=1
      if(draft===local&&cloud)cacheDraft(date,true)
    }
    if (sequence === loadSequence){
      if (!report.makeupExpired) {
        await applyFieldWork(date)
        await applyPrefillRows(date)
      }
      await nextTick()
      const baseline = copyDraft(autoDraftPayload(date))
      sharedDraftBase = baseline
      if (editable.value) {
        try {
          const currentStored = JSON.parse(localStorage.getItem(draftKey(date)) || 'null')
          const unchangedSinceLoad = !currentStored || (Boolean(local) && Number(currentStored._savedAt || 0) <= Number(local._savedAt || 0))
          if (unchangedSinceLoad) {
            if (draft && restoreAllowed) {
              const baseRevision = cloudDraftRevision('work-report', date)
              if (!currentStored || !draftContentEqual(currentStored, baseline) || currentStored._baseRevision !== baseRevision) {
                const savedAt = draft._savedAt || Date.parse(cloud?.updated_at || '') || local?._savedAt || Date.now()
                localStorage.setItem(draftKey(date), JSON.stringify({ ...baseline, _savedAt: savedAt, _baseRevision: baseRevision }))
              }
            } else if (currentStored?.report_date === date) {
              localStorage.removeItem(draftKey(date))
            }
          }
        } catch {/* 本地存储不可用时不影响当前会话编辑。 */}
      }
    }
    if(sequence===loadSequence)await carryUnfinished(date,sequence)
  }catch(error){if(sequence===loadSequence&&error?.code!=='ERR_CANCELED'){loadedDate.value='';ElMessage.error(error?.detail||'加载工作报告失败')}}
  finally{if(sequence===loadSequence)loading.value=false}
}
async function carryUnfinished(date,sequence=loadSequence){
 if(date!==reportBusinessDate()||loadedDate.value!==date||report.status==='finalized'||saving.value||report.unfinished_carryover_applied||readReportSettings(localStorage,owner).unfinishedMode!=='automatic')return
 try{
  const source=await getUnfinishedReportCarryover(date,{signal:loadController?.signal})
  if(sequence!==loadSequence||date!==props.reportDate||report.status==='finalized'||report.unfinished_carryover_applied||saving.value||readReportSettings(localStorage,owner).unfinishedMode!=='automatic')return
  if(!source.source_date)return
  const existing=(unfinishedRef.value?.getRows()||report.unfinished_tasks||[]).filter(row=>!isEmptyReportRow(row))
  const result=appendUnfinishedTasks(existing,source.tasks||[],date,source.source_date)
  report.unfinished_tasks=result.rows
  report.unfinished_carryover_applied=true
  await nextTick();dirtyCount.value=Math.max(1,dirtyCount.value);cacheDraft(date,true)
 }catch(error){if(error?.code!=='ERR_CANCELED'&&sequence===loadSequence)ElMessage.warning('未完成任务暂未能自动带入，请稍后重新打开报告重试；今日内容已保留')}
}
function reportSettingsChanged(event){
 if(event.type==='storage'&&event.key!==reportSettingsKey(owner))return
 if(event.detail?.owner&&event.detail.owner!==owner)return
 const latest=readReportSettings(localStorage,owner)
 expandedRegions.value=latest.expandedRegions
 unfinishedMode.value=latest.unfinishedMode
 if(!loading.value&&!saving.value&&!event.detail?.expandedRegions)carryUnfinished(props.reportDate)
}
function copyToday(){return businessDateTimeInputValue().slice(0,10)}
const copyConflictRef=ref()
const copyPickerVisible=ref(false),copySourceDate=ref(shiftReportDate(copyToday(),-1)),copying=ref(false),copySourceMode=ref('date')
const effectiveCopyDate=computed(()=>copySourceMode.value==='current'?props.reportDate:copySourceDate.value)
function openCopyPicker(){copySourceDate.value=shiftReportDate(copyToday(),-1);copySourceMode.value='date';copyPickerVisible.value=true}
async function copyToToday(sourceDate){
 if(copying.value||loading.value||saving.value)return
 const today=copyToday()
 if(!sourceDate||sourceDate===today){ElMessage.warning('请选择今日以外的报告日期');return}
 copying.value=true
 try{
  cacheDraft()
  const source=sourceDate===props.reportDate?{...report,items:sheetRef.value?.getRows()||report.items,unfinished_tasks:unfinishedRef.value?.getRows()||report.unfinished_tasks}:await previewDailyReport(sourceDate,false)
  let sourceLocal
  try{sourceLocal=JSON.parse(localStorage.getItem(draftKey(sourceDate))||'null')}catch{}
  const sourceCloud=sourceDate===props.reportDate?null:await readCloudDraft('work-report',sourceDate).catch(()=>null)
  const sourceDraft=sourceDate===props.reportDate?null:chooseDraft(sourceLocal,sourceCloud)
  const sourceItems=source.status==='finalized'?source.items:sourceDraft?.items||source.items||[]
  const currentToday=props.reportDate===today&&loadedDate.value===today
  const target=currentToday?{...report,items:sheetRef.value?.getRows()||report.items}:await previewDailyReport(today,false)
  if(target.status==='finalized'&&!(currentToday&&amending.value)){ElMessage.warning('今日报告已确认，请先在今日报告中开启允许的修订，再复制任务');return}
  let local
  try{local=JSON.parse(localStorage.getItem(draftKey(today))||'null')}catch{}
  const cloud=currentToday?null:await readCloudDraft('work-report',today).catch(()=>null)
  const previous=currentToday?autoDraftPayload(today):chooseDraft(local,cloud)||target
  const result=appendCopiedReportRows(previous.items||[],sourceItems,{autoNest:false})
  const sourceUnfinished=source.status==='finalized'?source.unfinished_tasks:sourceDraft?.unfinished_tasks??source.unfinished_tasks??[]
  const pending=readReportSettings(localStorage,owner).unfinishedMode==='copy'?appendUnfinishedTasks(previous.unfinished_tasks||[],sourceUnfinished,today,sourceDate):{rows:previous.unfinished_tasks||[],count:0}
  if(!result.count&&!pending.count){ElMessage.info('所选日期没有可追加的任务，或未完成任务已带入');return}
  const copiedSet=new Set(result.copiedKeys)
  if(result.count){const resolved=await copyConflictRef.value.review(result.rows,result.copiedKeys);if(!resolved)return;result.rows=resolved}
  const appliedWorkCount=result.rows.filter(row=>copiedSet.has(row.display_metadata?._feedback_key)).length
  if(currentToday){report.items=result.rows;report.unfinished_tasks=pending.rows;await nextTick();dirtyCount.value++;cacheDraft(today,true)}
  else{
   const snapshot={...normalizeReportDraft({report_date:today,amending:false,dinner:previous.dinner??target.dinner??null,work_time_leave:previous.work_time_leave??target.work_time_leave??{enabled:false,entries:[]},items:result.rows,unfinished_tasks:pending.rows,unfinished_carryover_applied:previous.unfinished_carryover_applied,supplemental_note:previous.supplemental_note||'',idle_minutes:previous.idle_minutes??null,idle_declaration_text:previous.idle_declaration_text,idle_declaration_confirmed:previous.idle_declaration_confirmed===true},today),_savedAt:Date.now(),_baseRevision:cloudDraftRevision('work-report',today)}
   localStorage.setItem(draftKey(today),JSON.stringify(snapshot));queueCloudDraft('work-report',today,snapshot)
   emit('update:report-date',today)
  }
  copyPickerVisible.value=false
  const message=appliedWorkCount||pending.count
   ?`已追加 ${appliedWorkCount} 项工作任务、${pending.count} 项未完成任务至今日，今日原有内容已保留。请按今日实际情况逐项修改、核对后再提交报告`
   :'已按所选方式处理复制内容，今日原有内容已保留'
  ElMessage.success(message)
 }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'复制未完成，请重试'))}finally{copying.value=false}
}
const editorContext=reactive({user_name:'',departments:[]})
const owner=localStorage.getItem('user_id')||'anonymous'
const initialReportSettings=readReportSettings(localStorage,owner)
const expandedRegions=ref(initialReportSettings.expandedRegions)
const unfinishedMode=ref(initialReportSettings.unfinishedMode)
const regionStatus=computed(()=>({
  idle:report.idle_minutes==null?'未填写':report.idle_minutes+'分钟'+(report.idle_declaration_confirmed?'':'（待确认）'),
  dinner:report.dinner?.eaten==null?'待选择':report.dinner.eaten?'有':'无',
  leave:report.work_time_leave?.enabled?'有':'无'
}))
function confirmIdle(){
  report.idle_declaration_text=idleDeclarationText
  onIdleChange()
}
const historyKey=`daily-report-task-history:${owner}`
const draftKey=date=>`daily-report-form-draft:${owner}:${date}`
const autoTaskHistoryPattern=/^(?:phone|wechat|wecom|email|qq|website|taobao|douyin|xiaohongshu|baidu|other)\s*-\s*.+\s*-\s*.+$/i
const cleanTaskHistory=list=>[...new Set((list||[]).filter(value=>typeof value==='string'&&value.trim()&&!value.includes('screenshot://')&&!autoTaskHistoryPattern.test(value.trim())).map(value=>value.trim()))].slice(0,200)
const taskHistory=ref([])
try{const saved=JSON.parse(localStorage.getItem(historyKey)||'[]');if(Array.isArray(saved))taskHistory.value=cleanTaskHistory(saved)}catch{/* 本地存储不可用时仍可编辑。 */}
function rememberTask(value){if(!value?.trim()||value.includes('screenshot://')||autoTaskHistoryPattern.test(value.trim()))return;taskHistory.value=cleanTaskHistory([value,...taskHistory.value]);try{localStorage.setItem(historyKey,JSON.stringify(taskHistory.value))}catch{/* 保留会话内历史。 */}}
function autoDraftPayload(date){return normalizeReportDraft({report_date:date,amending:amending.value,dinner:report.dinner,work_time_leave:report.work_time_leave,items:(sheetRef.value?.getRows()||report.items).filter(row=>!isEmptyReportRow(row)),unfinished_tasks:(unfinishedRef.value?.getRows()||report.unfinished_tasks).filter(row=>!isEmptyReportRow(row)),unfinished_carryover_applied:report.unfinished_carryover_applied===true,supplemental_note:report.supplemental_note,idle_minutes:report.idle_minutes,idle_declaration_text:report.idle_declaration_text,idle_declaration_confirmed:report.idle_declaration_confirmed},date)}
const prefillDate=props.reportDate
let prefillApplied=false
async function applyPrefillRows(date){
 if(report.makeupExpired)return
 if(prefillApplied||!props.prefillRows.length||date!==prefillDate)return
 if(report.status==='finalized'&&!amending.value){ElMessage.warning('该日工作报告已确认，请先点击修改一次，再添加执行任务');return}
 const current=sheetRef.value?.getRows()||report.items
 const keys=new Set(current.map(row=>row.display_metadata?.dispatch_capture_key).filter(Boolean))
 const rows=props.prefillRows.filter(row=>!keys.has(row.display_metadata?.dispatch_capture_key))
 prefillApplied=true
 if(!rows.length){ElMessage.info('该执行记录已在本日报告中，无需重复添加');return}
 report.items=[...current,...rows];await nextTick();dirtyCount.value++;cacheDraft(date,true)
}
watch(amending,value=>{
 if(value && report.idle_declaration_text!==idleDeclarationText)report.idle_declaration_confirmed=false
 if(value)void applyPrefillRows(props.reportDate)
})
let fieldWorkApplied = false
async function applyFieldWork(date) {
  const record = props.initialFieldWork
  if (!record || fieldWorkApplied || date !== reportBusinessDate(record.start_at)) return
  if (report.status === 'finalized' && !amending.value) {
    ElMessage.warning('该日工作报告已确认，请先点击「修改一次」开启修订')
    return
  }
  fieldWorkApplied = true
  const index = report.items.findIndex(row => row.display_metadata?.field_work_id === record.id)
  if (index >= 0) {
    await nextTick()
    sheetRef.value?.focusReportRow(index)
    return
  }
  const typePath = record.type_path
  const category = typePath[1] === 'bidding'
    ? (typePath[2] === 'accompany' ? '陪标' : '投标')
    : record.type_label.split(' / ').at(-1)
  const duration = Math.round((Date.parse(record.end_at) - Date.parse(record.start_at)) / 60000)
  const content = [
    record.type_label, record.client_name, `地点：${record.location}`,
    `${formatBusinessDateTimeMinute(record.start_at)} 至 ${formatBusinessDateTimeMinute(record.end_at)}`,
    record.companion_names ? `陪同人：${record.companion_names}` : '',
    record.notes,
  ].filter(Boolean).join('\n')
  report.items = [...report.items, {
    source_type: 'manual', source_id: record.id, task_type: '外勤工作',
    task_name: record.client_name || record.type_label,
    progress_content: content, duration_minutes: duration > 0 && duration <= 1440 ? duration : 0,
    display_metadata: { report_types: [`外勤工作::${category}`], field_work_id: record.id, _feedback_key: record.id },
  }]
  await nextTick()
  dirtyCount.value = 1
  cacheDraft(date)
  sheetRef.value?.focusReportRow(report.items.length - 1)
}
watch(amending, value => { if (value && !loading.value) void applyFieldWork(props.reportDate) })

let handledAnnotationProject
let warnedAnnotationProject
watch([() => props.annotationProject, () => props.reportDate, loadedDate, loading, saving, amending], async () => {
  const project = props.annotationProject
  if (!project || handledAnnotationProject === project || loading.value || saving.value ||
    loadedDate.value !== props.reportDate || props.reportDate !== reportBusinessDate() || !sheetRef.value) return
  if (!editable.value) {
    if (warnedAnnotationProject !== project) {
      warnedAnnotationProject = project
      ElMessage.warning(report.can_amend ? '当前工作报告已确认，请点击「修改一次」后填写' : '当前工作报告已确认，无法新增工作记录')
    }
    if (!report.can_amend) emit('annotation-project-applied', project.id)
    return
  }
  handledAnnotationProject = project
  const rows = sheetRef.value.getRows()
  if(project.technicalTask || project.conversationName){
    // 空报告从首行带入，保留其余空行供继续填写。
    const targetIndex=rows.every(isEmptyReportRow) ? 0 : rows.length
    rows[targetIndex]=project.technicalTask ? technicalChatReportRow(project.technicalTask) : conversationReportRow(project)
    report.items=rows
    await nextTick()
    onEditorChange(Math.max(1,dirtyCount.value))
    emit('annotation-project-applied',project.technicalTask?.id || 'conversation')
    await sheetRef.value?.focusReportRow(targetIndex,'textarea[aria-label$="具体任务"]')
    return
  }
  const type = project.type || 'annotation'
  const category = projectTypeNames[type]
  let index = rows.findIndex(row => row.source_type === 'manual' &&
    (project.id ? (row.display_metadata?.project_id === project.id || type === 'annotation' && row.display_metadata?.chat_annotation_project_id === project.id) : project.orderNo && row.display_metadata?.order_no === project.orderNo) &&
    row.display_metadata.report_types?.includes(category) && !row.progress_content?.trim())
  if (index === -1) {
    const row = newReportRow()
    updateRowTypes(row, [category])
    index = rows.length
    rows.push(row)
  }
  const row = rows[index]
  if (!row.task_name?.trim()) row.task_name = Array.from(project.name).slice(0, 255).join('')
  Object.assign(row.display_metadata, { selected_project_type: category, selected_project_name: project.name, order_no: project.orderNo || row.display_metadata.order_no || '',client_name:project.clientName||'',client_source:'project' })
  if (project.id) row.display_metadata.project_id = project.id
  if (type === 'annotation' && project.id) row.display_metadata.chat_annotation_project_id = project.id
  report.items = rows
  await nextTick()
  onEditorChange(Math.max(1, dirtyCount.value))
  emit('annotation-project-applied', project.id)
  await sheetRef.value?.focusReportRow(index, 'textarea[aria-label$="具体任务"]')
}, { flush: 'post' })

let localDraftTimer
let reconciling=false
function mergeKeepingEmptyRows(mergedRows,editorRows){
 const empties=(editorRows||[]).filter(isEmptyReportRow)
 return empties.length?[...mergedRows,...empties]:mergedRows
}
function applyMergedDraftToReport(merged,current){
 if(!draftContentEqual(merged.items,current.items))report.items=mergeKeepingEmptyRows(merged.items,sheetRef.value?.getRows())
 if(!draftContentEqual(merged.unfinished_tasks,current.unfinished_tasks))report.unfinished_tasks=mergeKeepingEmptyRows(merged.unfinished_tasks,unfinishedRef.value?.getRows())
 for(const key of ['unfinished_carryover_applied','work_time_leave','dinner','supplemental_note','idle_minutes','idle_declaration_text','idle_declaration_confirmed']){
  if(!draftContentEqual(merged[key],current[key]))report[key]=merged[key]
 }
}
function scheduleLocalDraft(){if(reconciling)return;clearTimeout(localDraftTimer);const date=props.reportDate;localDraftTimer=setTimeout(()=>{if(!reconciling&&date===props.reportDate)cacheDraft(date)},400)}
function cacheDraft(date=props.reportDate,force=false){
 clearTimeout(localDraftTimer)
 if(report.makeupExpired)return
 if((reconciling&&!force)||(report.status==='finalized'&&!amending.value)||loadedDate.value!==date||(!force&&!hasUnsavedChanges.value))return
 const current=autoDraftPayload(date)
 let value=current
 let snapshot={...value,_savedAt:Date.now(),_baseRevision:cloudDraftRevision('work-report',date)}
 try{
  const previous=JSON.parse(localStorage.getItem(draftKey(date))||'null')
  if(previous&&sharedDraftBase&&previous.report_date===date){
   value=normalizeReportDraft(mergeReportDrafts(sharedDraftBase,value,previous),date)
   snapshot={...value,_savedAt:Date.now(),_baseRevision:cloudDraftRevision('work-report',date)}
  }
  if(previous&&draftContentEqual(previous,value))snapshot=previous
  else localStorage.setItem(draftKey(date),JSON.stringify(snapshot))
  localDraftError.value=''
 }catch{localDraftError.value='浏览器备份失败，请检查存储空间；正在尝试同步云端'}
 queueCloudDraft('work-report',date,snapshot)
 if(!draftContentEqual(value,current)){
  applyMergedDraftToReport(value,current)
 }
 sharedDraftBase=copyDraft(value)
 window.dispatchEvent(new CustomEvent(REPORT_DRAFT_CHANGED,{detail:{owner,date,snapshot,source:draftSource}}))
 return snapshot
}
function receiveDraftChange(event){
 const {owner:sender,date,snapshot,source}=event.detail||{}
 if(reconciling||source===draftSource||sender!==owner||date!==props.reportDate||loading.value||!editable.value)return
 const current=autoDraftPayload(date)
 const merged=normalizeReportDraft(mergeReportDrafts(sharedDraftBase,current,snapshot),date)
 if(!draftContentEqual(merged,current))applyMergedDraftToReport(merged,current)
 sharedDraftBase=copyDraft(normalizeReportDraft(snapshot,date))
 dirtyCount.value=Math.max(1,dirtyCount.value)
}
function receiveStoredDraft(event){
 if(event.key!==draftKey(props.reportDate)||!event.newValue)return
 try{receiveDraftChange({detail:{owner,date:props.reportDate,snapshot:JSON.parse(event.newValue)}})}catch{/* 不采用损坏的跨窗口草稿。 */}
}
async function reconcileCloudDraft(date){
 clearTimeout(localDraftTimer)
 reconciling=true
 try{
  const snapshot=await recoverCloudDraft('work-report',date,async({base,local,remote})=>{
   conflictBackup.value={report_date:date,base,local,remote}
   // 双方内容先完整留存；选择冲突项版本后仍可下载核对原始数据。
   localStorage.setItem(`work-report-conflict-backup:${owner}:${date}`,JSON.stringify(conflictBackup.value))
   const normalizedBase=base?normalizeReportDraft({...base,report_date:base.report_date||date},date):null
   const mine=normalizeReportDraft({...local,report_date:local.report_date||date},date),theirs=normalizeReportDraft({...remote,report_date:remote.report_date||date},date)
   let result=reconcileReportDrafts(normalizedBase,mine,theirs)
   if(result.conflicts.length){
    try{await ElMessageBox.confirm(`两边同时修改了 ${result.conflicts.length} 项：${result.conflicts.slice(0,5).map(value=>value.slice(0,100)).join('；')}。请选择这些冲突项采用的版本；其余独立新增和修改均合并保留。关闭此提示将暂不保存，两边原始内容已备份。`,'核对工作报告草稿冲突',{confirmButtonText:'冲突项用本机版本',cancelButtonText:'冲突项用云端版本',distinguishCancelAndClose:true,type:'warning',zIndex:chatOverlayZIndex(panelRoot.value)})}
    catch(action){if(action==='cancel')result=reconcileReportDrafts(normalizedBase,mine,theirs,'remote');else throw new Error('已取消冲突处理，本机和云端内容均已保留')}
   }
   const merged={...normalizeReportDraft(result.draft,date),_savedAt:Date.now(),_baseRevision:cloudDraftRevision('work-report',date)}
   // 网络重试前也保留合并结果，不能再次把旧本机内容排入保存队列。
   applyRecoveredSnapshot(date,merged)
   return merged
  })
  applyRecoveredSnapshot(date,snapshot)
  await nextTick()
 }finally{reconciling=false}
}
function applyRecoveredSnapshot(date,snapshot){
 if(date!==props.reportDate)return
 conflictSyncPending=reportCloud.value.state!=='synced'
 const normalized=normalizeReportDraft(snapshot,date)
 for(const key of ['items','unfinished_tasks','unfinished_carryover_applied','work_time_leave','dinner','supplemental_note','idle_minutes','idle_declaration_text','idle_declaration_confirmed'])report[key]=normalized[key]
 sharedDraftBase=copyDraft(normalized)
 try{localStorage.setItem(draftKey(date),JSON.stringify(snapshot));localDraftError.value=''}catch{localDraftError.value='云端已保存，但浏览器备份未成功，请下载冲突前备份'}
 dirtyCount.value=Math.max(1,dirtyCount.value)
 window.dispatchEvent(new CustomEvent(REPORT_DRAFT_CHANGED,{detail:{owner,date,snapshot,source:draftSource}}))
}
async function handleConflictRecovery(){
 if(saving.value||loading.value||validating.value)return
 saving.value=true
 try{cacheDraft(props.reportDate,true);await reconcileCloudDraft(props.reportDate);submissionNotice('草稿冲突已处理，合并内容已保存云端，请核对任务后再提交报告','success')}
 catch(error){submissionNotice(getLocalizedErrorMessage(error,'草稿冲突尚未处理，内容已保留'),'warning')}
 finally{saving.value=false}
}
function downloadConflictBackup(){
 const url=URL.createObjectURL(new Blob([JSON.stringify(conflictBackup.value,null,2)],{type:'application/json'})),link=document.createElement('a')
 link.href=url;link.download=`工作报告冲突前备份-${conflictBackup.value.report_date}.json`;link.click();URL.revokeObjectURL(url)
}
function onUnfinishedChange(){submitNotice.value='';supplementDirty.value=true;scheduleLocalDraft()}
async function copyUnfinished(row){
 if(!editable.value)return
 const current=unfinishedRef.value?.getRows()||report.unfinished_tasks
 report.unfinished_tasks=[...current,copyToUnfinishedTask(row)];unfinishedExpanded.value=true
 await nextTick();onUnfinishedChange();ElMessage.success('已复制至未完成任务，请修改具体内容并选择预计耗时')
}
function onIdleChange(){submitNotice.value='';supplementDirty.value=true;scheduleLocalDraft()}
function onEditorChange(count){
  submitNotice.value=''
  dirtyCount.value=count
  // el-input 的 input 事件早于 update:modelValue，等待该轮赋值后再备份。
  nextTick(()=>{
    hasLunchWork.value=(sheetRef.value?.getRows()||report.items).some(item=>item.display_metadata?.lunch_overtime===true)
    scheduleLocalDraft()
  })
}
function changeDate(date){if(!date||date===props.reportDate)return;cacheDraft();emit('update:report-date',date)}
async function loadEditorContext(){try{const data=await getDailyReportEditorContext();Object.assign(editorContext,data);taskHistory.value=cleanTaskHistory([...taskHistory.value,...(data.task_history||[])])}catch(error){ElMessage.error(error?.detail||'读取姓名与部门失败')}}

function reportPayload() {
  syncSheetRows()
  return {
    dinner:report.dinner,work_time_leave:report.work_time_leave,
    supplemental_note: report.supplemental_note || null,
    idle_minutes:report.idle_minutes,
    idle_declaration_confirmed:report.idle_declaration_confirmed,
    unfinished_tasks:report.unfinished_tasks.map(normalizeUnfinishedTask),
    items: report.items.map(({ id, sort_order, ...item }) => ({
      ...item,
      result_content: item.result_content || null,
      display_metadata: item.display_metadata || null
    }))
  }
}

async function cancelAmendment(){
 if(saving.value||loading.value||validating.value)return
 try{await ElMessageBox.confirm('取消后将恢复上次已提交的报告，本次尚未提交的修改将被舍弃。是否继续？','取消本次修改',{type:'warning'})}catch{return}
 const date=props.reportDate;loading.value=true
 try{const data=await previewDailyReport(date,false);if(date!==props.reportDate)return
 clearTimeout(localDraftTimer);amending.value=false
 try{localStorage.removeItem(draftKey(date))}catch{}
 clearCloudDraft('work-report',date);applyReport(data);submitNotice.value=''
 }catch(error){ElMessage.error(getLocalizedErrorMessage(error,'取消修改失败，当前内容已保留'))}finally{loading.value=false}
}

async function validateTaskSheet(){
  try {
      if(dinnerRef.value&&!await dinnerRef.value.validate())return false
      if(workTimeLeaveRef.value&&!await workTimeLeaveRef.value.validate())return false
      if (!sheetRef.value || !await sheetRef.value.validate())return false
      try{if(unfinishedRef.value&&!await unfinishedRef.value.validate())return false}
      catch(error){unfinishedExpanded.value=true;await nextTick();await unfinishedRef.value?.focusFirstError?.();throw error}
    } catch (error) {
      // AppForm 已标红并定位字段；不再叠加顶部错误清单或缺填消息。
      return false
    }
 return true
}

async function save(finalize) {
  if (saving.value || validating.value) return
  if (loading.value || !editable.value) {
    submissionNotice('当前报告尚未加载完成或已确认，请等待加载完成后再操作')
    return
  }
  if (props.draftOnly || !finalize) {
    saving.value = true
    try {
      syncSheetRows()
      const date = props.reportDate
      const snapshot = cacheDraft(date, true)
      if (!snapshot) throw new Error('当前报告不可编辑，请刷新后重试')
      try{await saveCloudDraft('work-report', date, snapshot)}
      catch(error){if(cloudDraftStatus('work-report',date).state==='conflict')await reconcileCloudDraft(date);else throw error}
      submissionNotice(`已保存云端草稿，报告日期：${date}；尚未确认或发送`, 'success')
      emit('draft-saved',{report_date:date})
    } catch (error) {
      submissionNotice('云端草稿保存失败：' + getLocalizedErrorMessage(error, '请稍后重试'), 'error')
    } finally { saving.value = false }
    return
  }
  const date = props.reportDate
  const amendment = amending.value
  validating.value = true
  submitNotice.value = ''
  try {
    cacheDraft(date,true)
    if(!await validateTaskSheet())return
    if (date !== props.reportDate) {
      submissionNotice('报告日期已变化，请核对当前日期后重新提交')
      return
    }
    const payload = reportPayload()
    if (payload.items.some(item => !item.task_type?.trim() || (requiresProjectIdentity(item)&&!item.task_name?.trim()) || !item.progress_content?.trim())) {
      submissionNotice('尚未提交：请补全任务类型、具体任务及必填的项目名称')
      return
    }
    try {
      if (!idleTimeRef.value || !await idleTimeRef.value.validate()) {
        throw new Error('请填写休息时间并确认声明')
      }
    } catch {
      submissionNotice('尚未提交：请填写休息时间并确认声明')
      return
    }
    if (finalize) {
      const currentToday = reportBusinessDate()
      if (date !== currentToday) {
        await ElMessageBox.confirm(
          `您当前即将提交的是【${date}】的工作报告，与系统当前日期【${currentToday}】不一致！如果您是想提交今天的工作报告，请点击“返回核对”后使用“切回今日”或“将当前内容复制到今日”。确认要提交 ${date} 的报告吗？`,
          '跨日期提交提醒',
          { type: 'warning', confirmButtonText: `确认提交 ${date}`, cancelButtonText: '返回核对' }
        )
      }
      await ElMessageBox.confirm(`报告日期：${date}。`+(amending.value?'保存后将更新已提交的工作报告，并用完本日报告的一次修改机会，修改记录对查看人可见。是否保存？':'提交后将保存并发送该日期的工作报告，接收人可在系统「查看工作报告」中查看。首次提交后仅有一次修改机会，是否继续？'), '提交报告', { type: 'warning',confirmButtonText:amending.value?'提交修改':'提交报告',cancelButtonText:'返回核对' })
    }
    if (date !== props.reportDate) {
      submissionNotice('报告日期已变化，请核对当前日期后重新提交')
      return
    }
    saving.value = true
    const data=await (amending.value?amendDailyReport:finalizeDailyReport)(date, payload)
    if (!data?.id || data.report_date !== date || data.status !== (finalize || amendment ? 'finalized' : 'draft')) {
      throw new Error('未收到正确的保存结果，请刷新报告核对提交状态')
    }
    try{localStorage.removeItem(draftKey(date))}catch{/* 不影响数据库保存结果。 */}
    acknowledgeCloudDraft('work-report',date,data.edit_draft_revision||0)
    if(date===props.reportDate)applyReport(data)
    if(data.status==='finalized')window.dispatchEvent(new Event('work-report-lunch-changed'))
    submissionNotice(amendment ? '工作报告修订已保存，接收人可查看更新后的报告'
      : finalize ? `工作报告已保存并发送，报告日期：${date}，可在系统「查看工作报告」中查看` : '草稿已保存', 'success')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      if (date === props.reportDate && error?.detail?.includes?.('已超过补填期限')) {
        setMakeupStatus({ makeup_expired: true, makeup_message: error.detail })
      }
      submissionNotice('保存或提交未完成：' + getLocalizedErrorMessage(error, '请求失败，请稍后重试'), 'error')
      saving.value=false;await nextTick();await workTimeLeaveRef.value?.applyServerError?.(error)
    }
  } finally { saving.value = false; validating.value = false }
}

async function downloadReport() {
  exporting.value = true
  try {
    const blob = await exportDailyReport(props.reportDate)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url; link.download = `我的工作报告-${props.reportDate}.xlsx`
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url)
  } catch (error) { ElMessage.error(getLocalizedErrorMessage(error, '导出日报失败')) }
  finally { exporting.value = false }
}

function onReportHidden(){if(document.hidden)cacheDraft()}
function refreshAnnotationOperations(){if(saving.value||props.reportDate!==reportBusinessDate())return;cacheDraft();loadReport(false)}
function beforeUnload() {
  if (!hasUnsavedChanges.value) return
  cacheDraft()
}

watch(() => props.reportDate, async (_date,previousDate) => {
  submitNotice.value = ''
  cacheDraft(previousDate)
  supplementExpanded.value = false
  unfinishedExpanded.value=false
  await loadReport(false)
})
const stopUpdates=subscribe('daily_report_updated',event=>{if(event.user_id!==owner||event.report_date!==props.reportDate||saving.value)return;cacheDraft();loadReport(false)})
onMounted(() => { window.addEventListener('work-report-category-created',loadEditorContext);window.addEventListener(REPORT_SETTINGS_CHANGED,reportSettingsChanged);window.addEventListener('storage',reportSettingsChanged);loadReport(false); loadEditorContext();window.addEventListener(REPORT_DRAFT_CHANGED,receiveDraftChange);window.addEventListener('storage',receiveStoredDraft); window.addEventListener('annotation-operation-report-added',refreshAnnotationOperations);window.addEventListener('open-my-work-report',refreshAnnotationOperations);window.addEventListener('beforeunload', beforeUnload);document.addEventListener('visibilitychange',onReportHidden) })
onBeforeUnmount(() => { window.removeEventListener('work-report-category-created',loadEditorContext);window.removeEventListener(REPORT_SETTINGS_CHANGED,reportSettingsChanged);window.removeEventListener('storage',reportSettingsChanged);stopUpdates();cacheDraft();loadSequence++;loadController?.abort();window.removeEventListener(REPORT_DRAFT_CHANGED,receiveDraftChange);window.removeEventListener('storage',receiveStoredDraft);window.removeEventListener('annotation-operation-report-added',refreshAnnotationOperations);window.removeEventListener('open-my-work-report',refreshAnnotationOperations);window.removeEventListener('beforeunload', beforeUnload);document.removeEventListener('visibilitychange',onReportHidden)})
defineExpose({prepareClose(){if(saving.value||validating.value)return false;cacheDraft();return !localDraftError.value}})
</script>

<style scoped>
.report-identity{display:flex;flex-wrap:wrap;gap:10px 20px;align-items:center;padding:6px 0 10px}.report-date{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.report-date :deep(.el-date-editor){width:150px}.report-departments{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.daily-report-panel{min-width:0}.report-toolbar{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px}.toolbar-primary{display:flex;align-items:center;gap:10px;flex:1;min-width:0;flex-wrap:wrap}.toolbar-status,.toolbar-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.toolbar-actions{justify-content:flex-end;flex-shrink:0}.sheet-tip{display:inline-flex;align-items:center;gap:4px;font-size:12px;line-height:1.4;color:var(--el-color-info)}.supplement-section{margin-top:8px;border:1px solid var(--el-border-color-lighter);border-radius:6px;background:var(--el-bg-color);overflow:hidden}.supplement-trigger{display:flex;align-items:center;width:100%;min-height:38px;padding:7px 12px;border:0;background:var(--el-fill-color-light);color:var(--el-text-color-primary);cursor:pointer;text-align:left}.supplement-trigger:hover{background:var(--el-fill-color)}.supplement-trigger:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:-2px}.supplement-trigger__title{font-size:14px;font-weight:600}.supplement-trigger__status{margin-left:8px;padding:1px 7px;border-radius:10px;background:var(--el-color-primary-light-9);color:var(--el-color-primary);font-size:12px}.supplement-trigger__hint{margin-left:auto;color:var(--el-text-color-secondary);font-size:12px}.supplement-trigger__arrow{margin-left:6px;transition:transform .2s}.supplement-trigger__arrow.is-expanded{transform:rotate(180deg)}.supplement-form{padding:10px 12px 12px}.supplement-form :deep(.el-form-item){margin-bottom:0}
@media(max-width:768px){.report-toolbar{align-items:flex-start;flex-direction:column}.toolbar-primary{width:100%}.toolbar-actions{width:100%;justify-content:flex-start}}
</style>

<style scoped>.report-feedback-section{margin-top:20px;padding:16px;border:1px solid #dbe3ec;border-radius:8px}</style>

<style scoped>.report-writing-guide{display:grid;gap:8px;line-height:1.6;white-space:normal}.report-autosave-state{font-size:13px;color:#475569;border-top:1px solid var(--el-border-color-lighter);padding-top:8px}</style>
<style scoped>.unfinished-content{padding:12px}.unfinished-content>.sheet-tip{margin-bottom:10px}</style>

<style scoped>.report-dinner-with-status{display:flex;flex-direction:column;gap:10px;min-height:100%;height:100%;box-sizing:border-box}.report-submission-corner{display:flex;justify-content:flex-end;margin-top:auto;padding-top:4px}</style>
<style scoped>.report-date.is-non-today :deep(.el-input__wrapper){box-shadow:0 0 0 1px var(--el-color-warning) inset;background-color:#fffbeb}.non-today-alert{margin-bottom:8px}.non-today-alert__content{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;width:100%}.non-today-alert__actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}</style>
