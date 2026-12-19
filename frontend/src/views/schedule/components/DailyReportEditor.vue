<template>
  <div class="report-editor-shell">
    <div v-if="!unfinished&&!planning&&!singleTask" :key="regionDate" :class="$slots['meal-record']?'report-meal-regions':'report-lunch-region'">
    <details v-if="$slots.idle" class="report-meal-region" :open="expandedRegions.includes('idle')">
      <summary :class="{'required-region':editable}">休息时间 · {{regionStatus.idle}}</summary>
      <slot name="idle" />
    </details>
    <component :is="$slots['meal-record']?'details':'div'" ref="lunchRegion" :class="{'report-meal-region':!!$slots['meal-record']}" :open="expandedRegions.includes('lunch')">
    <summary v-if="$slots['meal-record']">中午加班 · {{lunchChoice?'有':'无'}}{{onlyLunch||projectFilter?'（筛选中）':''}}</summary>
    <div class="lunch-report-tools"><span>是否有中午加班？</span><el-radio-group v-if="editable" :model-value="lunchChoice" @update:model-value="setLunchChoice"><el-radio :value="true">有</el-radio><el-radio :value="false">无</el-radio></el-radio-group><el-tag v-else :type="lunchChoice?'warning':'info'">{{lunchChoice?'有中午加班':'无中午加班'}}</el-tag>
      <template v-if="lunchChoice">
        <el-alert title="声明：本人确认午休期间实际开展了工作，且未因此顺延下午上班时间。" type="warning" :closable="false" />
        <p class="lunch-report-instructions"><strong>填写说明：</strong>请如实填写12:00–13:30内的实际项目和工作时段，各项目时段不得重叠。</p>
        <el-checkbox v-if="editable" :model-value="lunchConfirmed" @update:model-value="confirmLunch">我确认上述中午加班声明</el-checkbox>
        <el-button v-if="editable" :disabled="!lunchConfirmed" @click="addLunch">新增中午加班行</el-button>
      </template>
      <ReportProjectFilter v-model="projectFilter" v-model:only-lunch="onlyLunch" show-lunch />
    </div>
    </component>
    <details v-if="$slots['meal-record']" class="report-meal-region report-dinner-region" :open="expandedRegions.includes('dinner')">
      <summary :class="{'required-region':editable}">晚餐 · {{regionStatus.dinner}}</summary>
      <slot name="meal-record" />
    </details>
    <details v-if="$slots['work-time-leave']" class="report-meal-region" :open="expandedRegions.includes('leave')">
      <summary>工作时间请假 · {{regionStatus.leave}}</summary>
      <slot name="work-time-leave" />
    </details>
    </div>
  <AppForm ref="form" :model="model" class="report-editor" :aria-label="unfinished?'未完成任务表单':'工作报告表单'" @submit.prevent>
    <ReportProjectFilter v-if="unfinished||planning||singleTask" v-model="projectFilter" v-model:only-lunch="onlyLunch" :show-lunch="!unfinished" />
    <div class="report-editor__scroll" v-loading="loading">
      <table class="report-grid"><thead><tr><th class="index">序号</th><th class="types">任务/项目类型（可多选）</th><th class="order">订单号</th><th class="project">项目名称</th><th class="client">客户名</th><th class="task">具体任务</th><th v-if="!unfinished" class="quantity">工作量</th><th v-if="!unfinished" class="unit">单位</th><th class="duration">{{unfinished?'预计耗时':planning?'预计需要时间':'耗时'}}</th><th class="action"></th></tr></thead>
      <tbody><tr v-for="(row,index) in model.rows" :key="reportRowKey(row)" v-show="matchesRow(row)" :data-report-row="index" :class="{'is-system':row.source_type==='system_event','is-child':parentRowKey(row),'is-lunch-overtime':row.display_metadata.lunch_overtime}">
        <td class="index"><strong>{{outline[index]}}</strong><el-tag v-if="row.display_metadata.lunch_overtime" type="warning" size="small">中午加班</el-tag><small v-if="parentRowKey(row)" class="child-label">└ 二级</small><small v-if="row.source_type==='system_event'" title="系统记录自动汇总">系统</small></td>
        <td :class="{'editable-cell':!locked(row)&&!parentRowKey(row),'editable-cell--select':!locked(row)&&!parentRowKey(row)}" @click="focusCell($event,row)"><div v-if="isTechnicalSupport(row)&&!locked(row)&&!parentRowKey(row)"><el-button link type="primary" @click="openProjectPicker(row)">关联项目（选填）</el-button><el-button v-if="row.display_metadata.project_id" link @click="unlinkSupportProject(row)">取消关联</el-button></div><span v-if="parentRowKey(row)" class="inherited">↳ 类型随上级</span><template v-else><el-form-item data-dialog-field-search-label="任务类型" :prop="`rows.${index}.display_metadata.report_types`" :rules="[{type:'array',required:!locked(row),min:1,message:'请选择类型',trigger:'change'}]"><div ><ReportTypeSelector :model-value="row.display_metadata.report_types" :categories="localCategories" :rows="model.rows" :common-types="localCommonTypes" :disabled="locked(row)||(singleTask&&!planning)" :label="`第${index+1}行任务类型`" @commit="value=>updateTypes(row,value)" @create="openCustom(row)" @common-change="setCommonTypes" /></div></el-form-item><el-form-item v-if="row.display_metadata.report_types.includes('其他项目')" :prop="`rows.${index}.display_metadata.custom_project_type`" :rules="[{required:true,whitespace:true,message:'填写具体项目类型',trigger:'blur'}]"><el-input v-model="row.display_metadata.custom_project_type" placeholder="具体项目类型" :disabled="locked(row)||!canAddProjectCategory" maxlength="80" @input="changed" /></el-form-item><el-form-item v-for="parent in customParents(row)" :key="parent" :prop="`rows.${index}.display_metadata.custom_work_types.${parent}`" :rules="[{required:true,whitespace:true,message:'请输入具体'+parent,trigger:'blur'}]"><el-input v-model="row.display_metadata.custom_work_types[parent]" :placeholder="'请输入具体'+parent" :aria-label="'具体'+parent" :disabled="locked(row)" maxlength="80" @input="changed" /></el-form-item><el-form-item v-if="row.display_metadata.report_types.includes('开发工作')&&!row.display_metadata.technical_task_id&&!locked(row)" :prop="`rows.${index}.display_metadata.technical_task_id`" :rules="[{required:true,message:'请选择或新增开发任务，保存后自动生成任务编号',trigger:'change'}]"><el-button link type="primary" @click="openDevelopmentPicker(row)">选择或新增开发任务</el-button></el-form-item></template></td>
        <td :class="{'editable-cell':!locked(row)&&!parentRowKey(row)&&!(singleTask&&!planning)&&!row.display_metadata.project_id,'editable-cell--text':!locked(row)&&!parentRowKey(row)&&!(singleTask&&!planning)&&!row.display_metadata.project_id}" @click="focusCell($event,row)"><el-form-item data-dialog-field-search-label="订单号" :prop="`rows.${index}.display_metadata.order_no`" :rules="[{required:!locked(row)&&requiresProjectIdentity(row),whitespace:true,message:'请填写订单号',trigger:'blur'}]"><ReadonlyField v-if="['resource_development','meeting'].includes(row.display_metadata.source)&&row.display_metadata.linked_projects?.length" :model-value="row.display_metadata.order_no" type="textarea" source="auto" /><ReportItemLink v-else-if="row.display_metadata.order_no&&(locked(row)||parentRowKey(row)||(singleTask&&!planning)||row.display_metadata.project_id||row.display_metadata.technical_task_id)" :row="row" kind="project" :text="row.display_metadata.order_no" /><ReadonlyField v-else-if="parentRowKey(row)||(singleTask&&!planning)||row.display_metadata.project_id" :model-value="row.display_metadata.order_no || '随上级'" source="auto" /><el-input v-else v-model="row.display_metadata.order_no" :aria-label="`第${index+1}行订单号`" :placeholder="requiresProjectIdentity(row)?'必填：选择项目后带入':'选填：无关联项目可留空'" :disabled="locked(row)" maxlength="100" @input="orderInput(row)" @blur="checkOrder(row)" @change="checkOrder(row)" @paste="paste($event,index,0)" /></el-form-item></td>
        <td :class="{'editable-cell':!locked(row)&&!parentRowKey(row)&&!row.display_metadata.project_id,'editable-cell--text':!locked(row)&&!parentRowKey(row)&&!row.display_metadata.project_id}" @click="focusCell($event,row)"><el-form-item data-dialog-field-search-label="项目名称" :prop="`rows.${index}.task_name`" :rules="[{required:!locked(row)&&requiresProjectIdentity(row),whitespace:true,message:'请填写项目名称',trigger:'blur'}]"><span v-if="parentRowKey(row)" class="inherited">↳ 项目随上级</span><ReadonlyField v-else-if="row.display_metadata.source==='meeting' || ['resource_development','meeting'].includes(row.display_metadata.source)&&row.display_metadata.linked_projects?.length" :model-value="row.display_metadata.selected_project_name||row.task_name" type="textarea" source="auto" /><ReportVocabularyClients v-else-if="isVocabulary(row)" :model-value="row.display_metadata.vocabulary_clients||[]" :fallback-text="row.task_name" :disabled="locked(row)" :label="`第${index+1}行词汇整理客户简称`" @change="setVocabularyClients(row,$event)" /><ReadonlyField v-else-if="row.display_metadata.project_id||row.display_metadata.technical_task_id" :model-value="row.display_metadata.technical_task_id?(row.display_metadata.selected_project_name||row.task_name):row.task_name" source="auto" /><el-input v-else v-model="row.task_name" data-screenshot-editor="own" type="textarea" :autosize="{minRows:2,maxRows:5}" :aria-label="`第${index+1}行项目名称`" :placeholder="requiresProjectIdentity(row)?'必填：选择项目后带入':'选填：无关联项目可留空'" :disabled="locked(row)" maxlength="255" @input="changed" @paste="paste($event,index,1)" /></el-form-item></td>
        <td data-dialog-field-search-label="客户名" data-dialog-field-search-aliases="客户名称 客户全称 客户简称"><ReadonlyField v-if="['resource_development','meeting'].includes(row.display_metadata.source)&&row.display_metadata.linked_projects?.length" :model-value="reportClientName(row)" type="textarea" source="auto" /><ReportClientSelect v-else-if="!locked(row)&&!parentRowKey(row)&&!autoProjectClient(row)" :model-value="reportClientName(row)?{id:row.display_metadata.sub_client_id||row.display_metadata.client_id||'',name:reportClientName(row)}:null" :label="`第${index+1}行客户名`" @change="setClient(row,$event)" /><ReadonlyField v-else :model-value="reportClientName(row)" :placeholder="row.display_metadata.project_id?'未关联客户':'选择项目后自动带出'" :aria-label="`第${index+1}行客户名`" source="auto" /></td>
        <td :class="{'editable-cell':!locked(row),'editable-cell--text':!locked(row)}" @click="focusCell($event,row)" @keydown.capture="handleTaskKeydown($event,row)"><el-form-item data-dialog-field-search-label="具体任务" :prop="`rows.${index}.progress_content`" :rules="[{required:!locked(row),whitespace:true,message:'填写具体任务',trigger:'blur'}]"><ScreenshotText v-if="locked(row) && screenshotIds(row.progress_content).length" :text="row.progress_content" /><ReportItemLink v-else-if="locked(row)&&row.progress_content" :row="row" kind="task" :text="row.progress_content" /><LayoutTaskInput v-else-if="layoutDepartment&&!locked(row)" v-model="row.progress_content" v-model:choices="row.display_metadata.layout_task_choices" :presets="taskPresets" :label="`第${index+1}行具体任务`" @change="changed" @presets-change="emit('categories-change',$event)" /><el-input v-else autocomplete v-model="row.progress_content" allow-screenshots type="textarea" :autosize="{minRows:2,maxRows:6}" :fetch-suggestions="suggest" :trigger-on-focus="true" :aria-label="`第${index+1}行具体任务`" :disabled="locked(row)" maxlength="10000" placeholder="必填：填写本次具体工作内容" @input="changed" @change="remember(row.progress_content)" @select="remember(row.progress_content);changed()" @paste="paste($event,index,3)" /><ReportItemLink v-if="!locked(row)&&row.progress_content" :row="row" kind="task" text="查看任务" /></el-form-item><small v-if="row.display_metadata.source==='technical_development' && row.display_metadata.added_at" class="old-result">添加时间：{{formatBusinessDateTime(row.display_metadata.added_at)}}</small></td>
        <td :class="{'editable-cell':!locked(row),'editable-cell--text':!locked(row)}" @click="focusCell($event,row)" v-if="!unfinished"><el-form-item data-dialog-field-search-label="工作量" :prop="`rows.${index}.display_metadata.quantity`" :rules="[{required:!locked(row),validator:(_rule,value,done)=>locked(row)?done():quantityRule(_rule,value,done),trigger:'blur'}]"><el-input v-model="row.display_metadata.quantity" inputmode="decimal" :aria-label="`第${index+1}行工作量`" :placeholder="planning?'选填：非负数字':'必填：非负数字，如1、500'" :disabled="locked(row)" @input="changed" @paste="paste($event,index,4)" /></el-form-item></td>
        <td :class="{'editable-cell':!locked(row),'editable-cell--select':!locked(row)}" @click="focusCell($event,row)" v-if="!unfinished"><el-form-item data-dialog-field-search-label="单位" :prop="`rows.${index}.display_metadata.quantity_unit`" :rules="[{validator:(_rule,value,done)=>done(!locked(row)&&(!planning||row.display_metadata.quantity!==''&&row.display_metadata.quantity!=null)&&!value?.trim()?new Error('请选择单位'):undefined),trigger:'change'}]"><el-select v-model="row.display_metadata.quantity_unit" filterable allow-create default-first-option clearable :aria-label="`第${index+1}行单位`" :disabled="locked(row)"  :placeholder="planning?'有工作量时必填单位':'必填：选择或输入单位'" @change="changed"><el-option v-for="unit in units" :key="unit" :value="unit" :label="unit==='其他'?'其他（填写单位）':unit" /></el-select></el-form-item><el-form-item v-if="row.display_metadata.quantity_unit==='其他'" :prop="`rows.${index}.display_metadata.quantity_unit_other`" :rules="[{required:true,whitespace:true,message:'填写具体单位',trigger:'blur'}]"><el-input v-model="row.display_metadata.quantity_unit_other" placeholder="具体单位" :disabled="locked(row)" @input="changed" /></el-form-item></td>
        <td :class="{'editable-cell':!locked(row),'editable-cell--select':!locked(row),'lunch-duration-td':row.display_metadata.lunch_overtime}" @click="focusCell($event,row)"><el-form-item v-if="unfinished" data-dialog-field-search-label="预计耗时" :prop="`rows.${index}.display_metadata.estimated_duration`" :rules="[{required:!locked(row),message:'请选择预计耗时',trigger:'change'}]"><el-select v-model="row.display_metadata.estimated_duration" :disabled="locked(row)" placeholder="必填：选择预计耗时" :aria-label="`第${index+1}行预计耗时`" @change="changed"><el-option v-for="option in unfinishedDurationOptions" :key="option" :value="option" :label="option" /></el-select></el-form-item><div v-else-if="row.display_metadata.lunch_overtime" class="lunch-duration-cell"><el-form-item class="lunch-time-item" label="午间开始" data-dialog-field-search-label="午间开始" :prop="`rows.${index}.display_metadata.lunch_start`" :rules="lunchStartRules"><el-time-picker v-model="row.display_metadata.lunch_start" format="HH:mm" value-format="HH:mm" placeholder="开始时间" :default-value="lunchDefaultPickerDate('start')" :disabled-hours="() => lunchDisabledHours('start')" :disabled-minutes="hour => lunchDisabledMinutes('start', hour)" :disabled="locked(row)" :aria-label="`第${index+1}行午间开始`" @change="lunchTimeChanged(row, index)" /></el-form-item><el-form-item class="lunch-time-item" label="午间结束" data-dialog-field-search-label="午间结束" :prop="`rows.${index}.display_metadata.lunch_end`" :rules="lunchEndRules(row)"><el-time-picker v-model="row.display_metadata.lunch_end" format="HH:mm" value-format="HH:mm" placeholder="结束时间" :default-value="lunchDefaultPickerDate('end', row.display_metadata.lunch_start)" :disabled-hours="() => lunchDisabledHours('end', row.display_metadata.lunch_start)" :disabled-minutes="hour => lunchDisabledMinutes('end', hour, row.display_metadata.lunch_start)" :disabled="locked(row)" :aria-label="`第${index+1}行午间结束`" @change="lunchTimeChanged(row, index)" /></el-form-item><div class="lunch-duration-summary"><span class="lunch-duration-summary__label">午间耗时</span><ReadonlyField :model-value="row.duration_minutes > 0 ? durationLabel(row.duration_minutes) : ''" placeholder="选定时段后自动计算" source="auto" :aria-label="`第${index+1}行午间耗时`" /></div></div><el-form-item v-else data-dialog-field-search-label="耗时" :prop="`rows.${index}.duration_minutes`" :rules="[{required:!locked(row),validator:(_rule,value,done)=>done(!locked(row)&&!planning&&!(Number(value)>0)?new Error('请选择耗时'):undefined),trigger:'change'}]"><el-select v-model="row.duration_minutes" :class="{'report-pending-duration':!Number(row.duration_minutes)}" filterable :aria-label="`第${index+1}行耗时`" :disabled="locked(row)" @change="changed"><el-option :value="0" :label="planning?'选填：预计耗时':'必填：选择实际耗时'" /><el-option v-if="row.duration_minutes && !durationOptions.includes(row.duration_minutes)" :value="row.duration_minutes" :label="`${durationLabel(row.duration_minutes)}（${row.duration_minutes}分钟）`" /><el-option v-for="minutes in durationOptions" :key="minutes" :value="minutes" :label="durationLabel(minutes)" /></el-select></el-form-item></td>
        <td class="row-actions"><el-button v-if="allowCopyUnfinished&&!unfinished&&editable" link type="primary" :aria-label="`复制第${index+1}行至未完成任务`" @click="emit('copy-unfinished',row)">复制至未完成任务</el-button><el-popover v-if="!unfinished&&editable&&!singleTask&&!row.display_metadata.lunch_overtime" trigger="click" placement="left" :width="250"><div class="child-actions"><span>在本项目下新增二级工作行</span><el-input-number v-model="childCount" :min="1" :max="100" :precision="0" :aria-label="`第${index+1}行下级行数`" /><el-button type="primary" @click="addChildren(row,childCount)">生成下级</el-button></div><template #reference><el-button link type="primary" :aria-label="`第${index+1}行新增下级`">新增下级</el-button></template></el-popover><el-button v-if="editable&&!singleTask&&row.source_type==='manual'&&row.display_metadata?.source!=='consultation_handoff'" link type="danger" :aria-label="`删除第${index+1}行`" @click="remove(index)">删除</el-button></td>
      </tr><tr v-if="!model.rows.length"><td :colspan="unfinished?8:10" class="empty">暂无工作记录，点击“新增一行”填写。</td></tr></tbody></table>
    </div>
    <footer><template v-if="editable&&!singleTask"><el-button @click="add()">＋ 新增一行</el-button><el-input-number v-model="addCount" :min="1" :max="100" :precision="0" :step="1" step-strictly aria-label="新增行数" /><el-button @click="add(addCount)">新增多行</el-button></template><span v-if="!unfinished">合计 {{durationLabel(total)}}（{{total}}分钟）</span><small v-if="unfinished">未完成任务不计入实际耗时；无需填写工作量和单位。预计耗时单独保存。</small><small v-else>Tab 切换单元格；支持从 Excel 粘贴文字；具体任务支持截图和附件；订单号、项目名称及数字字段保持普通输入。仅笔译项目、口译项目、招聘项目、标注项目必填订单号和项目名称，其他类型可留空。</small></footer>
  </AppForm>
  <ReportDevelopmentPicker v-model="developmentPickerVisible" :dialog-z-index="developmentPickerZ" @selected="applyDevelopment" />
  <ReportProjectPicker v-model="projectPickerVisible" :allow-type-choice="pickerAllowsTypeChoice" :project-type="pickerType" @selected="applyProject" />
  <ReportCustomCategoryDialog ref="customDialog" :categories="localCategories" :can-add-project-category="canAddProjectCategory" @saved="data=>{localCategories=data.work_categories;emit('categories-change',data)}" @select="applyCustom" />
  </div>
</template>
<script setup>
import { useFilterSession } from '@/composables/useFilterSession'


import { screenshotIds } from '@/utils/screenshotReferences'
import ScreenshotText from '@/components/common/ScreenshotText.vue'
import {computed,nextTick,onBeforeUnmount,reactive,ref,watch} from 'vue'
import { scrollFormTarget } from '@/utils/formNavigation'
import { ElMessage, ElMessageBox } from 'element-plus'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import ReportItemLink from './ReportItemLink.vue'
import LayoutTaskInput from './LayoutTaskInput.vue'
import ReportVocabularyClients from './ReportVocabularyClients.vue'
import ReportClientSelect from './ReportClientSelect.vue'
import {formatBusinessDateTime} from '@/utils/dateTime'
import ReportDevelopmentPicker from './ReportDevelopmentPicker.vue'
import {unfinishedDurationOptions} from '@/utils/unfinishedReportTasks'
import {chatOverlayZIndex} from '@/utils/chatOverlay'
import ReportProjectPicker from '@/components/common/ReportProjectPicker.vue'
import {reportRowKey,parentRowKey,reportOutline,syncReportChildren,nestDuplicateOrder,appendChildRows,ensureReportKeys} from '@/utils/workReportHierarchy'
import {createDailyReportCategory} from '@/api/tasks'
import {matchesSearch} from '@/utils/searchMatching'
import {matchesReportContent} from '@/utils/workReportContentSearch'
import ReportTypeSelector from './ReportTypeSelector.vue'
import ReportProjectFilter from './ReportProjectFilter.vue'
import ReportCustomCategoryDialog from './ReportCustomCategoryDialog.vue'
import {durationLabel,durationOptions,newReportRow,reportClientName,applyReportProject,normalizeReportRow,updateRowTypes,validQuantity,defaultWorkCategories,appendReportRows,blockReportImages,requiresProjectIdentity,categoryValue,isEmptyReportRow,projectCategory,hasReportRowFollowingContent,clearReportRowTypeSelection,shouldConfirmDevelopmentContentOverwrite,parseClockMinutes,isValidLunchStart,isValidLunchWindow,lunchDurationMinutes,lunchDisabledHours,lunchDisabledMinutes,lunchDefaultPickerDate,LUNCH_OVERTIME_START_MINUTES,LUNCH_OVERTIME_END_MINUTES} from '@/utils/workReportForm'
const lunchRegion=ref(null)
function revealLunch(){
  if(lunchRegion.value?.tagName==='DETAILS'){
    lunchRegion.value.open=true
    lunchRegion.value.querySelector('summary')?.focus()
  }
}
const props=defineProps({initialRowCount:{type:Number,default:1},regionDate:String,expandedRegions:{type:Array,default:()=>[]},regionStatus:{type:Object,default:()=>({})},rows:{type:Array,default:()=>[]},singleTask:Boolean,planning:Boolean,unfinished:Boolean,allowCopyUnfinished:Boolean,editable:Boolean,loading:Boolean,layoutDepartment:Boolean,taskPresets:{type:Array,default:()=>[]},categories:{type:Object,default:()=>defaultWorkCategories},canAddProjectCategory:Boolean,categoryStorageReady:Boolean,commonTypes:{type:Array,default:()=>[]},history:{type:Array,default:()=>[]}})
const emit=defineEmits(['dirty-change','remember','categories-change','copy-unfinished','common-change'])
const model=reactive({rows:[]}),form=ref(),dirty=ref(0)
const addCount=ref(5),childCount=ref(1),lunchChoice=ref(false),lunchConfirmed=ref(false),projectFilter=ref(''),appliedProjectFilter=ref(''),onlyLunch=ref(false)
useFilterSession("views/schedule/components/DailyReportEditor.vue", { projectFilter, appliedProjectFilter })

let filterTimer
watch(projectFilter,value=>{clearTimeout(filterTimer);if(!value)appliedProjectFilter.value='';else filterTimer=setTimeout(()=>{appliedProjectFilter.value=value},400)})
const matchesRow=row=>(!onlyLunch.value||row.display_metadata.lunch_overtime)&&matchesReportContent(row,appliedProjectFilter.value)
const projectPickerVisible=ref(false),pickerType=ref(''),pickerAllowsTypeChoice=ref(false)
const isTechnicalSupport=row=>row.display_metadata.report_types.some(type=>type.split('::')[0]==='技术支持')
let pickerRow=null
const searchableProjectTypes=['笔译项目','口译项目','招聘项目','标注项目','配音项目','字幕项目','公证项目','认证项目','新咨询对接']
function projectType(row){return row.display_metadata.report_types.map(projectCategory).find(type=>searchableProjectTypes.includes(type))}
const isVocabulary=row=>row.display_metadata.report_types.some(type=>['非项目工作::词汇整理','研究工作::词汇与知识库整理'].some(prefix=>type===prefix||type.startsWith(prefix+'::')))
const autoProjectClient=row=>!!row.display_metadata.project_id&&(requiresProjectIdentity(row)||isTechnicalSupport(row))
function setClient(row,client){Object.assign(row.display_metadata,{client_id:client?.client_id||client?.id||'',sub_client_id:client?.kind==='sub_client'?client.id:'',client_name:client?.name||'',client_short_name:'',client_source:'manual'});changed()}
function setVocabularyClients(row,clients){if(locked(row))return;row.display_metadata.vocabulary_clients=clients;row.task_name=clients.map(client=>client.name).join('、');changed()}
function openProjectPicker(row){const type=projectType(row)||(isTechnicalSupport(row)?row.display_metadata.selected_project_type||'笔译项目':'');pickerAllowsTypeChoice.value=isTechnicalSupport(row);if(!type||locked(row)||!model.rows.includes(row))return;pickerRow=row;pickerType.value=type;projectPickerVisible.value=true}
function unlinkSupportProject(row){
 if(locked(row))return
 const metadata=row.display_metadata
 for(const key of ['project_id','selected_project_type','selected_project_name','order_no'])delete metadata[key]
 if(metadata.client_source==='project')for(const key of ['client_name','client_short_name','client_id','sub_client_id','client_source'])delete metadata[key]
 row.task_name='';changed()
}
function applyProject(project){
  if(!pickerRow||!model.rows.includes(pickerRow))return
  applyReportProject(pickerRow,project)
  pickerRow=null;form.value?.clearValidate();changed()
}
watch(projectPickerVisible,visible=>{if(!visible)pickerRow=null})
const developmentPickerVisible=ref(false),developmentPickerZ=ref(100040)
let developmentRow
function openDevelopmentPicker(row){if(locked(row)||parentRowKey(row)||!model.rows.includes(row))return;developmentRow=row;developmentPickerZ.value=Math.max(100040,chatOverlayZIndex(form.value?.$el)+4);developmentPickerVisible.value=true}
async function applyDevelopment(task){
 const row=developmentRow;developmentRow=null;if(!row||!model.rows.includes(row))return
 const incomingContent=String(task.content||'').slice(0,10000)
 let nextProgressContent=row.progress_content
 if(!String(row.progress_content||'').trim()){
  nextProgressContent=incomingContent
 }else if(shouldConfirmDevelopmentContentOverwrite(row.progress_content,incomingContent)){
  try{
   await ElMessageBox.confirm('当前行“具体任务”已填写内容，是否保留现有内容，或替换为所选开发任务的任务内容？','保留具体任务内容',{confirmButtonText:'保留现有内容',cancelButtonText:'替换为开发任务内容',distinguishCancelAndClose:true,type:'info'})
  }catch(action){
   if(action==='cancel')nextProgressContent=incomingContent
  }
  if(!model.rows.includes(row))return
 }
 row.task_name=String(task.name||'').slice(0,255);row.progress_content=nextProgressContent
 Object.assign(row.display_metadata,{technical_task_id:task.id,technical_task_no:task.task_no,order_no:task.task_no,arranger_id:task.arranger_id,arranger_name:task.arranger_name})
 form.value?.clearValidate();changed()
}
watch(developmentPickerVisible,value=>{if(!value)developmentRow=null})
const outline=computed(()=>reportOutline(model.rows))
const localCategories=ref(props.categories)
watch(()=>props.categories,value=>{localCategories.value=value})
const customDialog=ref(),localCommonTypes=ref(props.commonTypes)
let customTarget=null
watch(()=>props.commonTypes,value=>localCommonTypes.value=value)
function setCommonTypes(values){localCommonTypes.value=values;emit('common-change',values)}
function openCustom(row){if(locked(row))return;customTarget=row;const value=row.display_metadata.report_types[0]||'';const path=value.includes('::')?value.split('::'):searchableProjectTypes.includes(value)?['项目工作',value]:[value];customDialog.value.open(path)}
async function applyCustom(value){if(!model.rows.includes(customTarget))return;const parts=value.split('::'),direct=categoryValue(parts[0],parts[1]);await updateTypes(customTarget,[...customTarget.display_metadata.report_types.filter(type=>type!==direct&&!value.startsWith(type+'::')),value])}

const units=['个','份','页','字','次','人','其他']
watch(()=>props.rows,rows=>{
  const initialRows=rows.length || !props.editable || props.singleTask
    ? rows
    : Array.from({length:props.initialRowCount},newReportRow)
  model.rows=initialRows.map(row=>{const value=normalizeReportRow(row,{editable:props.editable});value.display_metadata.custom_work_types={...(value.display_metadata.custom_work_types||{})};return value})
  ensureReportKeys(model.rows);syncReportChildren(model.rows);lunchChoice.value=model.rows.some(row=>row.display_metadata.lunch_overtime);lunchConfirmed.value=lunchChoice.value&&model.rows.filter(row=>row.display_metadata.lunch_overtime).every(row=>row.display_metadata.lunch_overtime_confirmed===true);dirty.value=0},{immediate:true})
const total=computed(()=>model.rows.reduce((sum,row)=>sum+(Number(row.duration_minutes)||0),0))
const locked=row=>!props.editable||row.source_type==='system_event'
function changed(){if(!props.editable)return;syncReportChildren(model.rows);dirty.value++;emit('dirty-change',dirty.value)}
function setLunchChoice(value){if(!value&&model.rows.some(row=>row.display_metadata.lunch_overtime)){ElMessage.warning('请先删除中午加班行，再选择无');return}lunchChoice.value=value;if(value&&!model.rows.some(row=>row.display_metadata.lunch_overtime))lunchConfirmed.value=false;changed()}
function confirmLunch(value){lunchConfirmed.value=value;for(const row of model.rows)if(row.display_metadata.lunch_overtime)row.display_metadata.lunch_overtime_confirmed=value;changed()}
function addLunch(){if(!lunchConfirmed.value)return;const row=newReportRow();Object.assign(row.display_metadata,{lunch_overtime:true,lunch_overtime_confirmed:true,lunch_start:null,lunch_end:null});model.rows.push(row);ensureReportKeys(model.rows);changed()}
const lunchStartRules=[{required:true,message:'请选择午间开始时间',trigger:'change'},{validator:(_rule,value,done)=>done(!value||isValidLunchStart(value)?undefined:new Error('开始时间须在12:00–13:29内')),trigger:'change'}]
function lunchEndRules(row){return [{required:true,message:'请选择午间结束时间',trigger:'change'},{validator:(_rule,value,done)=>{if(!value)return done();const endMin=parseClockMinutes(value);if(endMin===null||endMin<=LUNCH_OVERTIME_START_MINUTES||endMin>LUNCH_OVERTIME_END_MINUTES)return done(new Error('结束时间须在12:01–13:30内'));if(row.display_metadata.lunch_start&&!isValidLunchWindow(row.display_metadata.lunch_start,value))return done(new Error('结束时间须晚于开始时间'));return done()},trigger:'change'}]}
function lunchTimeChanged(row,index){if(row.display_metadata.lunch_start==='')row.display_metadata.lunch_start=null;if(row.display_metadata.lunch_end==='')row.display_metadata.lunch_end=null;row.duration_minutes=lunchDurationMinutes(row.display_metadata.lunch_start,row.display_metadata.lunch_end);changed();nextTick(()=>{const fields=[];if(row.display_metadata.lunch_start)fields.push(`rows.${index}.display_metadata.lunch_start`);if(row.display_metadata.lunch_end)fields.push(`rows.${index}.display_metadata.lunch_end`);if(fields.length)form.value?.validateField(fields).catch(()=>{})})}
function customParents(row){return row.display_metadata.report_types.filter(value=>value.endsWith('::__custom__')).map(value=>value.split('::')[0])}
async function updateTypes(row,types){
  if(!model.rows.includes(row)||!Array.isArray(types)||locked(row))return
  if(locked(row)||types.length===row.display_metadata.report_types.length&&types.every(value=>row.display_metadata.report_types.includes(value)))return
  if(!types.length&&row.display_metadata.report_types.length){
    const hadFollowing=hasReportRowFollowingContent(row)
    clearReportRowTypeSelection(row)
    form.value?.clearValidate();changed()
    if(hadFollowing)ElMessage.info('已移除任务类型，已填写的具体任务等内容已保留')
    return
  }
  const selected=[...new Set(types.map(projectCategory).filter(type=>searchableProjectTypes.includes(type)))]
  if(selected.length>1){ElMessage.warning('一行只能关联一种项目类型，请新增一行填写其他项目');return}
  if(selected.length&&types.some(type=>['非项目工作::词汇整理','研究工作::词汇与知识库整理'].some(prefix=>type===prefix||type.startsWith(prefix+'::')))){ElMessage.warning('词汇整理按客户填写，请另增一行关联项目');return}
  const previous=projectType(row),hadAutoClient=autoProjectClient(row),wasDevelopment=row.display_metadata.report_types.includes('开发工作')
  if(selected.length&&types.includes('开发工作')){ElMessage.warning('开发任务与项目任务请分行填写');return}
  row.display_metadata.custom_work_types||={};updateRowTypes(row,types)
  if(!isVocabulary(row))delete row.display_metadata.vocabulary_clients
  if(previous!==selected[0]){delete row.display_metadata.project_id;delete row.display_metadata.selected_project_type;delete row.display_metadata.selected_project_name;if(previous){row.display_metadata.order_no='';row.task_name='';if(hadAutoClient){delete row.display_metadata.client_id;delete row.display_metadata.sub_client_id;delete row.display_metadata.client_name;delete row.display_metadata.client_short_name;delete row.display_metadata.client_source}}}
  if(wasDevelopment&&!types.includes('开发工作')){delete row.display_metadata.technical_task_id;delete row.display_metadata.technical_task_no;row.display_metadata.order_no='';row.task_name=''}
  form.value?.clearValidate();changed()
  if(types.includes('开发工作')&&!wasDevelopment)nextTick(()=>openDevelopmentPicker(row))
  if(selected[0]&&previous!==selected[0])nextTick(()=>openProjectPicker(row))
}
const autoTaskSuggestionPattern=/^(?:phone|wechat|wecom|email|qq|website|taobao|douyin|xiaohongshu|baidu|other)\s*-\s*.+\s*-\s*.+$/i
function isUsableTaskSuggestion(value){const text=String(value||'').trim();return Boolean(text)&&!text.includes('screenshot://')&&!autoTaskSuggestionPattern.test(text)}
function handleTaskKeydown(event, row) {
  if (event.key !== 'Enter' || event.isComposing || locked(row)) return
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  const hasModifier = event.shiftKey || event.ctrlKey || event.metaKey || event.altKey
  if (!hasModifier && target.getAttribute('aria-activedescendant')) return
  event.stopPropagation()
  if (!event.shiftKey) {
    event.preventDefault()
    const start = target.selectionStart ?? target.value.length
    const end = target.selectionEnd ?? start
    target.value = `${target.value.slice(0, start)}\n${target.value.slice(end)}`
    target.dispatchEvent(new Event('input', { bubbles: true }))
    nextTick(() => { target.setSelectionRange(start + 1, start + 1) })
  }
}
function remember(value){if(isUsableTaskSuggestion(value))emit('remember',value.trim())}
function suggest(query,callback){callback(props.history.filter(value=>isUsableTaskSuggestion(value)&&matchesSearch(value,query)).slice(0,30).map(value=>({value})))}
function quantityRule(_rule,value,done){done(props.planning&&(value===''||value==null)||value!==''&&value!=null&&validQuantity(value)?undefined:new Error('请填写非负数字工作量'))}
function add(count=1){if(!props.editable)return;try{appendReportRows(model.rows,count);changed()}catch(error){ElMessage.warning(error.message)}}
async function remove(index){const row=model.rows[index];if(!row||locked(row))return;if(model.rows.some(item=>parentRowKey(item)===reportRowKey(row))){ElMessage.warning('请先删除该项目的下级工作行');return}try{await ElMessageBox.confirm(`确定删除第${outline.value[index]}项工作记录吗？`,'确认删除',{type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'})}catch{return}const current=model.rows.indexOf(row);if(current<0||locked(row))return;if(model.rows.some(item=>parentRowKey(item)===reportRowKey(row))){ElMessage.warning('请先删除该项目的下级工作行');return}model.rows.splice(current,1);changed()}
const orderTimers=new Map()
function orderInput(row){changed();clearTimeout(orderTimers.get(reportRowKey(row)));orderTimers.set(reportRowKey(row),setTimeout(()=>checkOrder(row),400))}
function checkOrder(row){clearTimeout(orderTimers.get(reportRowKey(row)));if(!model.rows.includes(row))return;if(nestDuplicateOrder(model.rows,row)){ElMessageBox.alert('同一个项目应当填写在下一级！','重复订单号',{confirmButtonText:'知道了'}).catch(()=>{});form.value?.clearValidate();changed()}}
onBeforeUnmount(()=>{clearTimeout(filterTimer);for(const timer of orderTimers.values())clearTimeout(timer)})
function addChildren(row,count){try{appendChildRows(model.rows,row,count);changed();form.value?.clearValidate()}catch(error){ElMessage.warning(error.message)}}
function paste(event,index,column){
  if(!props.editable||(![2,3].includes(column)&&blockReportImages(event)))return
  if(props.singleTask&&(event.clipboardData?.getData('text/plain')||'').includes('\t')){event.preventDefault();ElMessage.warning('请逐项填写当前任务');return}
  const text=event.clipboardData?.getData('text/plain')||'';if(!text.includes('\t'))return
  event.preventDefault()
  const rows=text.replace(/\r/g,'').replace(/\n$/,'').split('\n').map(line=>line.split('\t'))
  for(let r=0;r<rows.length;r++){
    if(!model.rows[index+r])model.rows.push(newReportRow())
    const row=model.rows[index+r];if(locked(row))continue
    rows[r].forEach((value,c)=>{switch(column+c){case 0:if(parentRowKey(row))break;row.display_metadata.order_no=value.slice(0,100);break;case 1:if(parentRowKey(row)||isVocabulary(row))break;row.task_name=value.slice(0,255);break;case 2:break;case 3:row.progress_content=value.slice(0,10000);remember(value);break;case 4:row.display_metadata.quantity=value;break;case 5:row.display_metadata.quantity_unit=value;break;case 6:{const n=Number(value.replace(/分钟|小时/g,''));if(Number.isFinite(n))row.duration_minutes=Math.min(1440,Math.max(0,Math.round(n*(value.includes('小时')?60:1))));break}}})
  }
  for(const row of [...model.rows].reverse())if(nestDuplicateOrder(model.rows,row))ElMessage.info('同一个项目应当填写在下一级！')
  changed()
}
function getRows(){syncReportChildren(model.rows);return model.rows.map(row=>({...row,display_metadata:{...row.display_metadata}}))}
async function validate(){const filled=model.rows.filter(row=>!isEmptyReportRow(row));if(filled.length!==model.rows.length){model.rows=filled;changed();await nextTick()}projectFilter.value='';appliedProjectFilter.value='';onlyLunch.value=false;if(lunchChoice.value&&!model.rows.some(row=>row.display_metadata.lunch_overtime)){revealLunch();ElMessage.error('请新增中午加班行并填写实际项目和时段');throw new Error('请填写中午加班')}if(model.rows.some(row=>row.display_metadata.lunch_overtime)&&!lunchConfirmed.value){revealLunch();ElMessage.error('请先确认中午确实加班且未顺延下午上班');throw new Error('请确认中午加班声明')}const lunchWindows=model.rows.filter(row=>row.display_metadata.lunch_overtime&&isValidLunchWindow(row.display_metadata.lunch_start,row.display_metadata.lunch_end)).map(row=>[parseClockMinutes(row.display_metadata.lunch_start),parseClockMinutes(row.display_metadata.lunch_end)]).sort((a,b)=>a[0]-b[0]);if(lunchWindows.some((row,index)=>index&&lunchWindows[index-1][1]>row[0])){revealLunch();ElMessage.error('中午加班时段不能重叠');throw new Error('中午加班时段重叠')}syncReportChildren(model.rows);await nextTick();await form.value.validate();for(const row of model.rows){if(props.canAddProjectCategory&&row.display_metadata.report_types.includes('其他项目')&&row.display_metadata.custom_project_type?.trim()!=='其他项目'){const name=row.display_metadata.custom_project_type.trim();try{const data=await createDailyReportCategory({parent:'项目工作',name});emit('categories-change',data);updateRowTypes(row,row.display_metadata.report_types.map(value=>value==='其他项目'?categoryValue('项目工作',name):value));delete row.display_metadata.custom_project_type}catch(error){ElMessage.error(error.detail||'保存自定义项目选项失败');throw error}}for(const parent of customParents(row)){const name=row.display_metadata.custom_work_types[parent].trim();let data;try{data=await createDailyReportCategory({parent,name})}catch(error){ElMessage.error(error.detail||'保存自定义工作选项失败');throw error}emit('categories-change',data);updateRowTypes(row,row.display_metadata.report_types.map(value=>value===`${parent}::__custom__`?categoryValue(parent,name):value))}delete row.display_metadata.custom_work_types}return true}
function focusCell(event, row) {
  if (locked(row) || !(event.currentTarget instanceof HTMLElement)) return
  const target = event.target instanceof Element ? event.target : null
  if (target?.closest('a, button, input, textarea, select, label, .el-tag__close, .el-input__wrapper, .el-input__prefix, .el-input__suffix, .el-date-editor, .el-select__wrapper, .el-cascader, .field-readonly, .field-locked, .lunch-duration-cell')) return
  const cell = event.currentTarget
  const selectTrigger = cell.querySelector('.el-select__wrapper:not(.is-disabled), .el-cascader:not(.is-disabled)')
  if (selectTrigger instanceof HTMLElement) {
    selectTrigger.click()
    const input = selectTrigger.querySelector('input:not(:disabled):not([readonly])')
    if (input instanceof HTMLElement) input.focus()
    return
  }
  const field = cell.querySelector('textarea:not(:disabled):not([readonly]), input:not(:disabled):not([readonly]):not([type="hidden"])')
  if (field instanceof HTMLElement) field.focus()
}
async function focusReportRow(index, selector = 'input[inputmode="decimal"]') {
  projectFilter.value = ''
  appliedProjectFilter.value = ''
  onlyLunch.value = false
  await nextTick()
  const row = form.value?.$el.querySelector(`[data-report-row="${index}"]`)
  const input = row?.querySelector(selector) || row?.querySelector('input[inputmode="decimal"]')
  if (input) {
    scrollFormTarget(input)
    input.focus({ preventScroll: true })
  }
}
defineExpose({focusFirstError:()=>form.value?.locateFirstError(),getRows,validate,add,focusReportRow})
</script>
<style scoped>
.report-editor__scroll{overflow:auto;max-height:65vh;border:1px solid #dbe3ec;border-radius:6px}.report-grid{border-collapse:collapse;width:100%;min-width:1500px;table-layout:fixed}.report-grid th{position:sticky;top:0;z-index:2;background:#f1f5f9;color:#334155;text-align:left;padding:10px 8px;font-size:13px}.report-grid td{border:1px solid #e2e8f0;padding:6px;vertical-align:top;background:white;transition:background-color .15s ease}.report-grid tbody tr:hover td:not(.index){background:#fafcff}.report-grid td.editable-cell{cursor:text}.report-grid td.editable-cell--select{cursor:pointer}.report-grid td.editable-cell:hover{background:#f5f9ff}.report-grid td.editable-cell:focus-within{background:#eff6ff}.report-grid .index{width:48px;text-align:center;vertical-align:middle}.types{width:205px}.order{width:142px}.project{width:250px}.task{width:340px}.quantity{width:85px}.unit{width:100px}.duration{width:176px}.action{width:95px}.index small{display:block;color:#64748b;font-size:10px}.report-grid :deep(.el-form-item){margin-bottom:0}.report-grid :deep(.el-form-item + .el-form-item){margin-top:6px}.report-grid :deep(.el-form-item__content){position:relative}.report-grid :deep(.el-form-item__error){position:absolute;top:2px;left:2px;right:26px;height:32px;display:flex;align-items:center;padding:0 7px;border-radius:3px;background:#fff5f5;color:#dc2626;font-size:12px;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none;z-index:2;transition:opacity .12s ease}.report-grid td.editable-cell--text :deep(.el-form-item__error){right:6px}.report-grid :deep(.el-form-item.is-error:focus-within .el-form-item__error){opacity:0}.report-grid :deep(.el-input__wrapper),.report-grid :deep(.el-select__wrapper){box-shadow:0 0 0 1px #dce4ee inset;border-radius:4px;padding:3px 7px;background:#ffffff;transition:box-shadow .15s ease,background-color .15s ease}.report-grid :deep(.el-textarea__inner){box-shadow:0 0 0 1px #dce4ee inset;border-radius:4px;min-height:36px!important;padding:8px;line-height:20px;box-sizing:border-box;background:#ffffff;resize:none;transition:box-shadow .15s ease,background-color .15s ease}.report-grid td.editable-cell:hover :deep(.el-input__wrapper),.report-grid td.editable-cell:hover :deep(.el-select__wrapper),.report-grid td.editable-cell:hover :deep(.el-textarea__inner){box-shadow:0 0 0 1px #93c5fd inset}.report-grid :deep(.el-input__wrapper.is-focus),.report-grid :deep(.el-select__wrapper.is-focused),.report-grid :deep(.el-textarea__inner:focus){box-shadow:0 0 0 2px #409eff inset}.report-grid :deep(.el-form-item.is-error .el-input__wrapper),.report-grid :deep(.el-form-item.is-error .el-select__wrapper),.report-grid :deep(.el-form-item.is-error .el-textarea__inner){box-shadow:0 0 0 1px var(--el-color-danger) inset}.report-grid :deep(.el-select),.report-grid :deep(.el-cascader),.report-grid :deep(.el-autocomplete){width:100%}.is-system td,.is-system :deep(.el-textarea__inner),.is-system :deep(.el-input__wrapper),.is-system :deep(.el-select__wrapper){background:#f1f5f9}.old-result{display:block;color:#64748b;white-space:pre-wrap;padding:4px}.empty{padding:28px!important;text-align:left;color:#64748b}footer{display:flex;align-items:center;flex-wrap:wrap;gap:16px;padding:10px 0}footer span{font-weight:600}footer small{color:#64748b}
</style>

<style scoped>.category-form{display:flex;flex-direction:column;gap:12px}.category-form small{color:#64748b}footer :deep(.el-input-number){width:130px}</style>

<style scoped>.report-grid .is-child td{border-top-style:dashed;background:#eff6ff}.report-grid .is-child td:first-child{border-left:5px solid #409eff;padding-left:12px}.child-label{color:#2563eb!important;font-weight:600}.inherited{display:block;font-size:12px;color:#64748b;padding:12px 4px}.row-actions{vertical-align:middle;white-space:normal}.row-actions .el-button{margin:3px 0}.child-actions{display:flex;flex-direction:column;gap:12px}</style>
<style scoped>.report-grid :deep(.field-readonly .el-input__wrapper){background:#f1f5f9}</style>
<style>.report-type-options .el-cascader-menu__wrap.el-scrollbar__wrap{height:min(220px,36vh)}</style>

<style scoped>.lunch-report-tools,.report-project-filter{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;margin:8px 0}.lunch-report-tools .el-alert{width:100%}.lunch-report-instructions{width:100%;margin:0;color:#64748b;font-size:14px;line-height:1.6}.report-project-filter .el-input{width:220px}.report-project-filter__hint{font-size:12px;color:#64748b}.report-grid .is-lunch-overtime td:first-child{border-left:5px solid #e6a23c}.report-grid .is-lunch-overtime .el-tag{white-space:normal;margin-top:6px}.report-grid :deep(.el-date-editor){width:100%}.report-grid td.lunch-duration-td{cursor:default}.lunch-duration-cell{display:flex;flex-direction:column;gap:8px}.lunch-duration-cell :deep(.lunch-time-item){display:flex;flex-direction:column;align-items:stretch;margin:0}.lunch-duration-cell :deep(.el-form-item + .el-form-item){margin-top:0}.lunch-duration-cell :deep(.lunch-time-item .el-form-item__label){justify-content:flex-start;height:auto;line-height:18px;padding:0 0 4px 0;font-size:12px;color:#475569}.lunch-duration-cell :deep(.lunch-time-item .el-form-item__content){display:flex;flex-direction:column;align-items:stretch;line-height:normal;margin-left:0!important}.lunch-duration-cell :deep(.lunch-time-item .el-form-item__error){position:static;height:auto;margin-top:4px;padding:3px 6px;white-space:normal;line-height:1.35}.lunch-duration-cell :deep(.el-date-editor.el-input){width:100%}.lunch-duration-summary{display:flex;flex-direction:column;gap:4px}.lunch-duration-summary__label{font-size:12px;line-height:18px;color:#475569}</style>
<style scoped>.report-pending-duration :deep(.el-select__selected-item){color:var(--el-text-color-placeholder,#94a3b8)}</style>

<style scoped>.report-meal-regions{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;align-items:start;margin:12px 0}.report-meal-region{min-width:0;border:1px solid #e2e8f0;border-radius:6px;padding:12px;background:#fff}.report-meal-regions .lunch-report-tools{margin:0;align-content:start}.report-dinner-region :deep(.report-dinner){margin:0;padding:0;justify-content:flex-start}</style>

<style scoped>.lunch-report-tools>.report-project-filter{flex:0 0 100%;min-width:0;margin:0;padding-top:4px;gap:8px 12px}.lunch-report-tools>.report-project-filter :deep(.el-input){width:min(260px,100%)}.lunch-report-tools>.report-project-filter>span{flex-basis:100%}</style>

<style scoped>.report-grid th.client{width:200px}</style>

<style scoped>
.report-meal-region{padding:0;overflow-wrap:anywhere}
.report-meal-region>summary{cursor:pointer;padding:10px 12px;font-weight:600;color:#334155;font-size:14px;line-height:1.5}
.required-region::before{content:'*';color:var(--el-color-danger);margin-right:4px}
.report-dinner-region :deep(.dinner-choice .el-form-item__label::before){display:none}
.report-meal-region[open]{padding:0 12px 12px}
.report-meal-region[open]>summary{margin:0 -12px 10px;border-bottom:1px solid #e2e8f0}
.report-meal-region :deep(.report-idle-time){margin:0;padding:0;border:0}
@media(max-width:1000px){.report-meal-regions{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.report-meal-regions{grid-template-columns:1fr}}
</style>
