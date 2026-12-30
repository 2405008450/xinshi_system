<template>
 <div class="work-report-settings">
  <h3>填写报告时默认展开的区域</h3>
  <p>勾选的区域默认展开，未勾选的区域默认折叠。设置仅对本账号、当前浏览器生效。</p>
  <el-checkbox-group :model-value="settings.expandedRegions" aria-label="默认展开的区域" @update:model-value="expandedRegions=>changeSettings({expandedRegions})">
   <el-checkbox v-for="(name,key) in reportRegions" :key="key" :value="key">{{name}}</el-checkbox>
  </el-checkbox-group>
  <h3>未完成任务延续方式</h3>
  <p>设置仅对本账号、当前浏览器生效。今日已填写的内容始终保留。</p>
  <el-radio-group :model-value="settings.unfinishedMode" aria-label="未完成任务延续方式" @update:model-value="unfinishedMode=>changeSettings({unfinishedMode})">
   <el-radio value="automatic">每日自动延续（默认）</el-radio>
   <el-radio value="copy">随复制工作报告带入</el-radio>
  </el-radio-group>
  <p v-if="settings.unfinishedMode==='automatic'">打开今日未提交报告时，自动从此前最近一日的报告或草稿延续未完成任务。后一天再以前一天为来源；若中间没有填写报告，则沿用最近一日的记录。删除后的任务不会因刷新重新出现。已提交的今日报告不会自动改动。</p>
  <p v-else>点击“复制工作报告至今日”时，同时追加来源日期的未完成任务，可再编辑；重复复制不会重复追加相同未完成任务。</p>
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
  <h3>常用任务／项目类型设置</h3>
  <p>切换“我的常用／全部常用”，点击“整理选项”调整各级顺序、隐藏或恢复选项；在“全部常用”勾选类型后，点击“将所选加入我的常用”。分类选择窗口保留两个选项卡及新增自定义分类入口。</p>
  <ReportTypeSelector v-if="context" ref="selector" settings-mode :categories="context.work_categories" :common-types="context.common_types||[]" @common-change="context.common_types=$event" @create="customDialog.open()" />
  <div v-else><span v-if="!error">正在加载分类设置…</span><el-button v-else @click="loadContext">重试加载分类</el-button></div>
  <ReportCustomCategoryDialog ref="customDialog" :categories="context?.work_categories||{}" :can-add-project-category="context?.can_add_project_category" @saved="data=>Object.assign(context,data)" @select="value=>selector?.addType(value)" />
 </div>
</template>
<script setup>
import {onMounted,ref} from 'vue'
import {getDailyReportEditorContext} from '@/api/tasks'
import {readReportSettings,writeReportSettings,REPORT_SETTINGS_CHANGED,reportRegions} from '@/utils/workReportSettings'
import ReportTypeSelector from './ReportTypeSelector.vue'
import ReportCustomCategoryDialog from './ReportCustomCategoryDialog.vue'
const owner=localStorage.getItem('user_id')||'anonymous'
const settings=ref(readReportSettings(localStorage,owner)),context=ref(null),error=ref(''),selector=ref(),customDialog=ref()
function changeSettings(change){try{settings.value=writeReportSettings(localStorage,owner,change);error.value='';window.dispatchEvent(new CustomEvent(REPORT_SETTINGS_CHANGED,{detail:{owner,...change}}))}catch{error.value='设置未能保存，请检查浏览器存储空间后重试'}}
async function loadContext(){try{error.value='';context.value=await getDailyReportEditorContext()}catch{error.value='分类加载失败，请重试'}}
onMounted(loadContext)
</script>
<style scoped>
.work-report-settings{overflow:auto;min-height:0;padding:0 4px 12px;color:#334155}.work-report-settings h3{font-size:16px;margin:16px 0 10px}.work-report-settings p{font-size:13px;line-height:1.7;color:#64748b}.work-report-settings .el-radio-group{display:flex;flex-wrap:wrap;gap:8px 24px}.work-report-settings :deep(.report-type-selector){border:1px solid #e2e8f0;border-radius:6px;padding:12px}.work-report-settings :deep(.type-group-content){max-height:340px;overflow:auto}
</style>
