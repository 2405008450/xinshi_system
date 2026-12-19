<template>
  <el-card class="common-page-card compact-list-card mail-settings-card">
    <template #header>
      <div class="card-header"><div><h2>邮件设置</h2><CollapsibleHint><p>项目邮件和个人工作报告共用邮件组；成员来自启用且已绑定邮箱的系统用户。</p></CollapsibleHint></div><div class="header-actions"><el-button v-if="canWrite" type="primary" :loading="busy.users" @click="openGroup()">新增邮件组</el-button></div></div>
    </template>
    <el-alert :title="mailStatus.detail || '正在读取 SMTP 状态'" :type="mailStatus.configured ? (mailStatus.mode === 'test' ? 'warning' : 'success') : 'error'" :closable="false" show-icon />
    <el-alert
      class="sender-mode-alert"
      :title="mailStatus.project_sender_mode === 'personal' ? '项目邮件发件方式：当前操作用户的已验证个人邮箱' : '项目邮件发件方式：系统固定邮箱（兼容模式）'"
      :type="mailStatus.project_sender_mode === 'personal' ? 'success' : 'warning'"
      :closable="false"
      show-icon
    />
    <el-tabs v-loading="busy[activeTab]" v-model="activeTab" class="settings-tabs">
      <el-tab-pane label="邮件组" name="groups">
        <el-table :data="groups" v-loading="loading" border>
          <el-table-column prop="name" label="组名" min-width="150" />
          <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
          <el-table-column label="成员" min-width="320"><template #default="{ row }"><el-tag v-for="item in row.members" :key="item.user_id" class="member-tag">{{ item.display_name }} · {{ item.email }}</el-tag></template></el-table-column>
          <el-table-column label="状态" width="90"><template #default="{ row }"><el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag></template></el-table-column>
          <el-table-column v-if="canWrite" label="操作" width="150" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openGroup(row)">编辑</el-button><el-button link type="danger" @click="removeGroup(row)">删除</el-button></template></el-table-column>
        </el-table>
      </el-tab-pane>
      <el-tab-pane label="项目默认收件组" name="policies" lazy>
        <CollapsibleHint><el-alert
          class="policy-tip"
          title="默认主送组可以留空；仅配置抄送组时，发送预览中需要手动选择至少一名主送人。"
          type="info"
          :closable="false"
          show-icon
        /></CollapsibleHint>
        <el-alert v-if="sectionError.policies" type="error" :closable="false" :title="sectionError.policies">
          <el-button link @click="loadSection('policies')">重新加载</el-button>
        </el-alert>
        <div v-if="ready.policies" class="policy-form">
          <section v-for="item in projectTypes" :key="item.value" class="policy-section">
            <AppForm :ref="el => policyFormRefs[item.value] = el" :model="policies[item.value]" :rules="mailPolicyRules(policies[item.value])" label-width="110px">
            <h3>{{ item.label }}</h3>
            <el-form-item label="默认主送组" prop="to_group_ids"><el-select v-model="policies[item.value].to_group_ids" multiple filterable placeholder="主送或抄送至少选择一组" style="width:100%"><el-option v-for="group in activeGroups" :key="group.id" :label="group.name" :value="group.id" /></el-select></el-form-item>
            <el-form-item label="默认抄送组"><el-select v-model="policies[item.value].cc_group_ids" multiple filterable placeholder="请选择默认抄送组" style="width:100%"><el-option v-for="group in activeGroups" :key="group.id" :label="group.name" :value="group.id" /></el-select></el-form-item>
            <el-button v-if="canWrite" type="primary" plain :loading="policySaving[item.value]" @click="savePolicy(item.value)">保存{{ item.label }}策略</el-button>
            </AppForm>
          </section>
        </div>
      </el-tab-pane>
      <el-tab-pane label="工作报告收件策略" name="daily-reports" lazy>
        <CollapsibleHint><el-alert title="为每位用户配置固定的工作报告主送组和抄送组；用户发送时只能查看收件人，不能临时修改。" type="info" :closable="false" show-icon class="policy-tip" /></CollapsibleHint>
        <el-alert v-if="sectionError['daily-reports']" type="error" :closable="false" :title="sectionError['daily-reports']">
          <el-button link @click="loadSection('daily-reports')">重新加载</el-button>
        </el-alert>
        <el-table v-if="ready['daily-reports']" :data="dailyReportPolicies" v-loading="loading" border>
          <el-table-column prop="user_name" label="用户" min-width="130" fixed="left" />
          <el-table-column prop="email" label="发件邮箱" min-width="210" show-overflow-tooltip>
            <template #default="{ row }">{{ row.email || '未配置' }}</template>
          </el-table-column>
          <el-table-column label="个人授权" width="110">
            <template #default="{ row }"><el-tag :type="row.mail_account_verified ? 'success' : (row.mail_account_bound ? 'warning' : 'info')">{{ row.mail_account_verified ? '已验证' : (row.mail_account_bound ? '待验证' : '未绑定') }}</el-tag></template>
          </el-table-column>
          <el-table-column label="主送组" min-width="260">
            <template #default="{ row }"><el-select v-model="row.to_group_ids" multiple filterable collapse-tags collapse-tags-tooltip :disabled="!canWrite" style="width:100%"><el-option v-for="group in activeGroups" :key="group.id" :label="group.name" :value="group.id" /></el-select></template>
          </el-table-column>
          <el-table-column label="抄送组" min-width="260">
            <template #default="{ row }"><el-select v-model="row.cc_group_ids" multiple filterable collapse-tags collapse-tags-tooltip :disabled="!canWrite" style="width:100%"><el-option v-for="group in activeGroups" :key="group.id" :label="group.name" :value="group.id" /></el-select></template>
          </el-table-column>
          <el-table-column v-if="canWrite" label="操作" width="90" fixed="right">
            <template #default="{ row }"><el-button link type="primary" :loading="row._saving" @click="saveDailyReportPolicy(row)">保存</el-button></template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>
    <DraggableFormDialog v-model="groupDialog" @closed="groupFormRef?.clearValidate()" :title="groupForm.id ? '编辑邮件组' : '新增邮件组'" width="min(680px, calc(100vw - 32px))">
      <AppForm ref="groupFormRef" :model="groupForm" :rules="groupRules" label-width="90px">
        <el-form-item label="组名" prop="name"><el-input v-model="groupForm.name" maxlength="100" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="groupForm.description" maxlength="500" /></el-form-item>
        <el-form-item label="成员" prop="user_ids">
          <InternalMailRecipientSelector
            v-model="groupForm.user_ids"
            :users="users"
            placeholder="请选择邮件组成员"
          />
          <CollapsibleHint><div class="el-form-item__help">停用或清空邮箱的用户会自动移出；成员可清空，空组不能作为有效收件人。</div></CollapsibleHint>
        </el-form-item>
        <el-form-item label="启用"><el-switch v-model="groupForm.is_active" /></el-form-item>
      </AppForm>
      <template #footer><el-button @click="groupDialog=false">取消</el-button><el-button type="primary" :loading="groupSaving" @click="saveGroup">保存</el-button></template>
    </DraggableFormDialog>
  </el-card>
</template>

<script setup>
import { useFilterSession } from '@/composables/useFilterSession'

import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as mailApi from '@/api/businessMails'
import * as userApi from '@/api/users'
import InternalMailRecipientSelector from '@/components/common/InternalMailRecipientSelector.vue'
import { hasPermission } from '@/utils/permission'
import { mailPolicyRules } from '@/utils/mailPolicyForm.js'

const canWrite = hasPermission('system:mail_settings:write')
const loading = ref(false); const activeTab = ref('groups');
useFilterSession("views/system/MailSettings.vue", { activeTab })
 const groupDialog = ref(false)
const groups = ref([]); const users = ref([]); const dailyReportPolicies = ref([]); const mailStatus = reactive({})
const projectTypes = [{value:'translation',label:'笔译项目'},{value:'interpretation',label:'口译项目'},{value:'annotation',label:'标注项目'},{value:'recruitment',label:'招聘项目'}]
const policies = reactive(Object.fromEntries(projectTypes.map((item)=>[item.value,{to_group_ids:[],cc_group_ids:[]}])) )
const policyFormRefs = {}, policySaving = reactive({})
const groupFormRef=ref(null),groupSaving=ref(false)
const groupRules={name:[{required:true,whitespace:true,max:100,message:'请填写组名（最多100字）',trigger:'blur'}]}
const groupForm = reactive({id:'',name:'',description:'',is_active:true,user_ids:[]})
const activeGroups = computed(()=>groups.value.filter((item)=>item.is_active))

const ready=reactive({}), busy=reactive({}), sectionError=reactive({})
async function loadSection(tab){
  if(!['policies','daily-reports'].includes(tab)||ready[tab]||busy[tab])return
  busy[tab]=true
  sectionError[tab]=''
  try{
    if(tab==='policies'){
      const items=await Promise.all(projectTypes.map(item=>mailApi.getMailPolicy(item.value)))
      items.forEach((row,index)=>Object.assign(policies[projectTypes[index].value],{
        to_group_ids:[...(row.to_group_ids||[])],cc_group_ids:[...(row.cc_group_ids||[])]
      }))
    }else{
      const items=await mailApi.getDailyReportMailPolicies()
      dailyReportPolicies.value=items.map(row=>({...row,to_group_ids:[...(row.to_group_ids||[])],
        cc_group_ids:[...(row.cc_group_ids||[])],_saving:false}))
    }
    ready[tab]=true
  }catch(error){sectionError[tab]=error.detail||'收件策略加载失败'}
  finally{busy[tab]=false}
}
watch(activeTab,loadSection)
async function load(){
  loading.value=true
  try{
    groups.value=await mailApi.getMailGroups()
  }catch(error){ElMessage.error(error.detail||'加载邮件组失败')}
  finally{loading.value=false}
}
const openGroup=async(row=null)=>{
  if(busy.users)return
  busy.users=true
  try{users.value=await userApi.getUsers({skip:0,limit:500})}
  catch(error){ElMessage.error(error.detail||'读取邮件组成员失败');return}
  finally{busy.users=false}
  Object.assign(groupForm,row?{id:row.id,name:row.name,description:row.description||'',is_active:row.is_active,user_ids:[...row.user_ids]}:{id:'',name:'',description:'',is_active:true,user_ids:[]});groupDialog.value=true}
const saveGroup=async()=>{
  if(groupSaving.value)return
  if(!await groupFormRef.value?.validate().catch(()=>false))return
  if(groupSaving.value)return
  groupSaving.value=true
  try{
    const payload={name:groupForm.name.trim(),description:groupForm.description.trim()||null,is_active:groupForm.is_active,user_ids:groupForm.user_ids}
    if(groupForm.id)await mailApi.updateMailGroup(groupForm.id,payload)
    else await mailApi.createMailGroup(payload)
    groupDialog.value=false
    ElMessage.success('邮件组已保存')
    await load()
  }catch(error){await groupFormRef.value?.applyServerErrors(error);ElMessage.error(error.detail||'保存失败')}
  finally{groupSaving.value=false}
}
const removeGroup=async(row)=>{try{await ElMessageBox.confirm(`确认删除邮件组“${row.name}”吗？`,'提示',{type:'warning'});await mailApi.deleteMailGroup(row.id)
  for(const policy of [...Object.values(policies),...dailyReportPolicies.value]){
    for(const field of ['to_group_ids','cc_group_ids'])policy[field]=policy[field].filter(id=>id!==row.id)
  }
  ElMessage.success('已删除');await load()}catch(error){if(error!=='cancel'&&error!=='close')ElMessage.error(error.detail||'删除失败')}}
const savePolicy=async(type)=>{if(policySaving[type])return;if(!await policyFormRefs[type]?.validate().catch(()=>false))return;if(policySaving[type])return;policySaving[type]=true;try{await mailApi.updateMailPolicy(type,policies[type]);ElMessage.success('项目邮件策略已保存')}catch(error){await policyFormRefs[type]?.applyServerErrors(error);ElMessage.error(error.detail||'保存策略失败')}finally{policySaving[type]=false}}
const saveDailyReportPolicy=async(row)=>{if(row._saving)return;row._saving=true;try{const saved=await mailApi.updateDailyReportMailPolicy(row.user_id,{to_group_ids:row.to_group_ids,cc_group_ids:row.cc_group_ids});Object.assign(row,saved,{_saving:false});ElMessage.success(`${row.user_name}的工作报告收件策略已保存`)}catch(error){ElMessage.error(error.detail||'保存工作报告策略失败')}finally{row._saving=false}}
onMounted(()=>{
  void load()
  void loadSection(activeTab.value)
  mailApi.getMailStatus().then(status=>Object.assign(mailStatus,status))
    .catch(error=>ElMessage.error(error.detail||'读取邮件状态失败'))
})
</script>

<style scoped>
.page-header{display:flex;align-items:center;justify-content:space-between;gap:16px}.page-header h2{margin:0}.page-header p{margin:6px 0 0;color:var(--el-text-color-secondary)}.sender-mode-alert{margin-top:10px}.settings-tabs{margin-top:18px}.member-tag{margin:2px 6px 2px 0}.policy-form{max-width:860px}.policy-section{margin-bottom:18px;padding:16px;border:1px solid var(--el-border-color-lighter);border-radius:8px}.policy-section h3{margin:0 0 14px}.policy-tip{margin-bottom:12px}
</style>
