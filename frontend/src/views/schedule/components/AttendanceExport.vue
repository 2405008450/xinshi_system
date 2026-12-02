<template>
  <WindowPopover v-model:visible="visible" title="导出考勤记录" trigger="click" placement="bottom-end" :width="760" popper-class="attendance-export-popover" @show="open">
    <template #reference><el-button :loading="exporting">导出考勤（汇总＋明细）</el-button></template>
    <div class="attendance-export-content">
      <CollapsibleHint><p>按所选日期导出全部匹配记录，不受列表分页限制。部门、人员留空表示全体；同时选择时取交集。</p></CollapsibleHint>
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="日期范围" prop="dates"><el-date-picker :teleported="false" v-model="form.dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" :clearable="false" /></el-form-item>
        <el-form-item label="部门" prop="department"><el-select :teleported="false" v-model="form.department" clearable filterable placeholder="全部部门" aria-label="导出考勤部门" @change="form.user_ids=[]"><el-option v-for="item in directory.departments" :key="item.id" :value="String(item.id)" :label="item.name" /></el-select></el-form-item>
        <el-form-item label="人员" prop="user_ids"><el-select :teleported="false" v-model="form.user_ids" multiple clearable filterable collapse-tags collapse-tags-tooltip placeholder="全体人员，可搜索并多选" aria-label="导出考勤人员" :filter-method="filterPeople" @visible-change="query=''" @clear="query=''"><el-option v-for="person in people" :key="person.id" :value="String(person.id)" :label="`${person.name}（${person.username}）`" /></el-select></el-form-item>
      </AppForm>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <div class="attendance-export-actions"><el-button :disabled="exporting" @click="reset">清空部门及人员</el-button><el-button @click="visible=false">关闭</el-button><el-button type="primary" :loading="exporting" :disabled="loading||!!directoryError" @click="download">导出 Excel</el-button></div>
    </div>
  </WindowPopover>
</template>
<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import {computed,reactive,ref} from 'vue'
import {ElMessage} from 'element-plus'
import WindowPopover from '@/components/common/WindowPopover.vue'
import api from '@/api/index'
import {exportAttendance} from '@/api/attendance'
import {downloadBlob} from '@/utils/filePreview'
import {matchesSearchFields} from '@/utils/searchMatching'
const props=defineProps({start:String,end:String})
const visible=ref(false),exporting=ref(false),loading=ref(false),error=ref(''),directoryError=ref(''),query=ref(''),formRef=ref()
const directory=reactive({departments:[],people:[]}),form=reactive({dates:[],department:'',user_ids:[]})
const rules={dates:[{validator:(_rule,value,done)=>Array.isArray(value)&&value.length===2&&value[0]&&value[1]&&value[0]<=value[1]?done():done(new Error('请选择有效的开始及结束日期')),trigger:'change'}]}
const people=computed(()=>directory.people.filter(person=>(!form.department||(person.departments||[]).some(item=>String(item.id)===form.department))&&matchesSearchFields([person.name,person.username],query.value)))
function filterPeople(value){query.value=value}
function reset(){form.department='';form.user_ids=[];query.value=''}
async function open(){
 if(!form.dates.length&&props.start&&props.end)form.dates=[props.start,props.end]
 loading.value=true;error.value='';directoryError.value=''
 try{Object.assign(directory,await api.get('/attendance/export-directory'))}
 catch(e){directoryError.value=error.value=e.detail||'人员和部门加载失败，请关闭后重试'}finally{loading.value=false}
}
async function download(){
 if(exporting.value||loading.value||directoryError.value||!await formRef.value.validate().catch(()=>false))return
 exporting.value=true;error.value=''
 const [start,end]=form.dates
 try{
  const blob=await exportAttendance({anchor:start,period:'month',company:true,date_start:start,date_end:end,department:form.department,user_ids:form.user_ids.length?form.user_ids:undefined})
  downloadBlob(blob,`考勤-${start}至${end}-汇总及明细.xlsx`)
  ElMessage.success('考勤记录已导出')
 }catch(e){error.value=typeof e.detail==='string'?e.detail:'导出失败，请稍后重试'}finally{exporting.value=false}
}
</script>
<style>
.attendance-export-popover{max-width:calc(100vw - 32px);box-sizing:border-box}.attendance-export-content{max-height:min(560px,calc(100vh - 120px));overflow-y:auto}.attendance-export-content p{color:#64748b;line-height:1.6}.attendance-export-content .el-select,.attendance-export-content .el-date-editor{width:100%;box-sizing:border-box}.attendance-export-actions{display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap}
</style>
