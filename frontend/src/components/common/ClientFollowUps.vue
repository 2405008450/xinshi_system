<template>
  <el-empty v-if="!clientId" description="请先保存客户，再登记跟进情况" />
  <section v-else ref="bodyRef" v-loading="loading || savingRows" class="client-follow-ups">
    <div class="follow-up-actions">
      <el-button v-if="canWrite" type="primary" :disabled="editing || loading || !!error" @click="begin">新增跟进情况</el-button>
      <el-button :disabled="saving" @click="load">刷新</el-button>
      <el-button v-if="canWrite" type="primary" :disabled="!pending.length || loading" :loading="savingRows" @click="saveRows">保存客户跟进</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
    <el-card v-if="editing" shadow="never">
      <AppForm ref="formRef" :model="draft" :rules="rules" label-position="top" :disabled="saving">
        <el-row :gutter="16">
          <el-col :xs="24" :md="12"><el-form-item label="跟进日期" prop="followed_on">
            <el-date-picker v-model="draft.followed_on" type="date" value-format="YYYY-MM-DD" format="YYYY年MM月DD日"
              placeholder="请选择跟进日期" style="width:100%" />
          </el-form-item></el-col>
          <el-col :xs="24" :md="12"><el-form-item label="跟进人" prop="followed_by">
            <el-input v-model="draft.followed_by" maxlength="100" placeholder="请输入跟进人" />
          </el-form-item></el-col>
        </el-row>
        <el-form-item label="跟进情况" prop="content">
          <el-input v-model="draft.content" type="textarea" :rows="4" maxlength="10000" show-word-limit placeholder="请输入跟进情况" />
        </el-form-item>
        <el-button type="primary" :loading="saving" @click="save">保存跟进</el-button>
        <el-button :disabled="saving" @click="editing=false">取消</el-button>
        <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" />
      </AppForm>
    </el-card>
    <el-alert title="加入客户跟进行动的客户会自动显示在这里；行动中保存的客户情况、跟进内容及人员信息同步更新。" type="info" :closable="false" />
    <el-table :data="items" border empty-text="暂无跟进记录">
      <el-table-column label="来源 / 客户跟进行动" min-width="200"><template #default="{row}">
        <FollowUpActionDetails v-if="row.source==='action'" :action-id="row.action_id">客户跟进行动 · {{formatDate(row.action_date)}}{{row.action_name?' · '+row.action_name:''}}</FollowUpActionDetails>
        <template v-else>客户档案登记</template>
      </template></el-table-column>
      <el-table-column label="跟进日期" width="150"><template #default="{row}">{{formatDate(row.followed_on)}}</template></el-table-column>
      <el-table-column prop="followed_by" label="跟进/填写人" width="150" />
      <el-table-column label="主负责人" width="150"><template #default="{row}"><FollowUpActionDetails v-if="row.source==='action'" :action-id="row.action_id" owner>{{row.responsible_name||'-'}}</FollowUpActionDetails><span v-else>-</span></template></el-table-column>
      <el-table-column label="客户情况说明" width="168"><template #default="{row}"><ScreenshotInput allow-screenshots v-if="canWrite&&row.source==='action'" v-model="row.customer_description" type="textarea" :rows="3" maxlength="10000" :disabled="savingRows" :aria-label="'客户情况说明 '+row.id" /><ScreenshotText v-else :text="row.customer_description||'-'" /></template></el-table-column>
      <el-table-column label="跟进情况" min-width="300"><template #default="{row}"><ScreenshotInput allow-screenshots v-if="canWrite&&row.source==='action'" v-model="row.content" type="textarea" :rows="3" maxlength="10000" :disabled="savingRows" :aria-label="'跟进情况 '+row.id" /><ScreenshotText v-else :text="row.content || (row.source==='action'?'已加入行动，尚未填写跟进情况':'-')" /></template></el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total" :page-sizes="[10,20,50]"
      layout="total, sizes, prev, pager, next" @current-change="load" @size-change="page=1;load()" />
  </section>
</template>
<script setup>
import {createUuid} from '@/utils/uuid'
import {ref,reactive,computed,watch,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import {businessDateTimeInputValue} from '@/utils/dateTime'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import FollowUpActionDetails from './FollowUpActionDetails.vue'
import ScreenshotInput from './ScreenshotInput.vue'
import ScreenshotText from './ScreenshotText.vue'
import {waitForScreenshotUploads} from '@/utils/screenshotUploads'
import {notifyClientFollowUpChanged,listenClientFollowUpChanges} from '@/utils/clientFollowUpSync'
const props=defineProps({clientId:String,canWrite:Boolean})
const items=ref([]),total=ref(0),page=ref(1),pageSize=ref(10),loading=ref(false),saving=ref(false)
const editing=ref(false),error=ref(''),saveError=ref(''),defaults=ref({}),draft=ref({}),formRef=ref()
const bodyRef=ref(),savingRows=ref(false),draftRows=reactive(new Map()),baseline=reactive(new Map())
const signature=row=>JSON.stringify([row.customer_description,row.content])
const pending=computed(()=>[...draftRows.values()].filter(row=>baseline.get(row.id)!==signature(row)))
const rules={
  followed_on:[{required:true,message:'请选择跟进日期',trigger:'change'}],
  followed_by:[{required:true,whitespace:true,message:'请填写跟进人',trigger:'blur'}],
  content:[{required:true,whitespace:true,message:'请填写跟进情况',trigger:'blur'}],
}
const formatDate=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
let request,saveRequest
async function load(){
  request?.abort()
  const current=request=new AbortController()
  if(!props.clientId)return
  loading.value=true
  error.value=''
  try{
    const data=await api.get(`/clients/${props.clientId}/follow-ups`,{
      params:{page:page.value,page_size:pageSize.value},signal:current.signal,
    })
    if(current.signal.aborted)return
    items.value=data.items.map(row=>{
      if(row.source!=='action')return row
      const previous=draftRows.get(row.id)
      if(previous&&baseline.get(row.id)!==signature(previous))return previous
      draftRows.set(row.id,row);baseline.set(row.id,signature(row));return draftRows.get(row.id)
    });total.value=data.total;defaults.value=data.defaults
  }catch(e){if(!current.signal.aborted)error.value=getLocalizedErrorMessage(e,'跟进记录加载失败')}
  finally{if(!current.signal.aborted)loading.value=false}
}
function begin(){
  draft.value={id:createUuid(),content:'',followed_on:businessDateTimeInputValue().slice(0,10),
    followed_by:defaults.value.followed_by||''}
  saveError.value='';editing.value=true
}
async function save(){
  if(saving.value||!props.canWrite||!await formRef.value?.validate().catch(()=>false))return
  saving.value=true;saveError.value=''
  const current=saveRequest=new AbortController()
  try{
    await api.post(`/clients/${props.clientId}/follow-ups`,{...draft.value},{signal:current.signal})
    if(current.signal.aborted)return
    editing.value=false;page.value=1;ElMessage.success('跟进情况已保存');notifyClientFollowUpChanged({clientId:props.clientId});await load()
  }catch(e){if(!current.signal.aborted)saveError.value=getLocalizedErrorMessage(e,'保存跟进失败')}
  finally{saving.value=false}
}
async function saveRows(){
  if(savingRows.value||!props.canWrite)return
  savingRows.value=true;error.value=''
  try{
    if(!await waitForScreenshotUploads(bodyRef.value)){error.value='附件上传失败，请处理后再保存';return}
    for(const row of pending.value){
      const data=await api.put(`/clients/follow-up-actions/${row.action_id}/items/${row.id}`,{revision:row.revision,customer_description:row.customer_description,content:row.content,followed_on:row.followed_on,followed_at:row.followed_at,followed_by:row.followed_by,planned_contact_id:row.planned_contact_id||null})
      row.revision=data.revision;if(data.followed_by!==undefined)row.followed_by=data.followed_by;if(data.followed_on)row.followed_on=data.followed_on;if(data.followed_at)row.followed_at=data.followed_at;baseline.set(row.id,signature(row));notifyClientFollowUpChanged({clientId:props.clientId,actionId:row.action_id})
    }
    ElMessage.success('客户跟进已保存并同步');await load()
  }catch(e){error.value=getLocalizedErrorMessage(e,'保存失败，未保存的修改已保留')}
  finally{savingRows.value=false}
}
const stopSync=listenClientFollowUpChanges(detail=>{if(!savingRows.value&&!saving.value&&(!detail.clientId||detail.clientId===props.clientId))void load()})
watch(()=>props.clientId,()=>{editing.value=false;page.value=1;items.value=[];total.value=0;draftRows.clear();baseline.clear();saveRequest?.abort();void load()},{immediate:true})
onBeforeUnmount(()=>{stopSync();request?.abort();saveRequest?.abort()})
</script>
<style scoped>
.client-follow-ups{display:grid;gap:14px;min-width:0}
.follow-up-actions{display:flex;gap:8px}
.follow-up-content{white-space:pre-wrap;overflow-wrap:anywhere}
.el-pagination{flex-wrap:wrap}
</style>
