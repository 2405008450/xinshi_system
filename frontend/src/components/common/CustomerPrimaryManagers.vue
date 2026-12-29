<template>
  <div class="customer-primary-managers" v-loading="loading">
    <el-alert v-if="!clientId" title="请先保存客户，再查看主负责客户经理。" type="info" :closable="false"/>
    <template v-else>
      <details :key="'sales:'+clientId+':'+(subClientId||'')" class="responsibility-card" data-dialog-field-search-label="销售经理"><summary>销售经理</summary><el-tag type="info">待开发</el-tag></details>
      <details :key="'client:'+clientId+':'+(subClientId||'')" class="responsibility-card" data-dialog-field-search-label="客户经理" data-dialog-field-search-aliases="主负责客户经理、交接及转交项目">
        <summary>客户经理</summary>
        <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="load">重新加载</el-button></el-alert>
        <template v-if="data">
          <div class="primary-heading"><strong>{{data.name}} · 主负责客户经理</strong><el-tag>{{sourceLabel(data)}}</el-tag></div>
          <ReadonlyField :model-value="names(data.primaries)" source="auto" placeholder="未确定"/>
          <p v-if="data.tie">项目数量并列最多的人员共同列为默认主负责人，可调整。</p>
          <p>未手动指定时，系统按四类项目统计，登记项目最多的客户经理为主负责人，子订单不重复计数。<template v-if="!subClientId">统计包含子客户项目，子客户主负责人也会汇入。</template></p>
          <p>仍无主负责人时，系统从{{subClientId?'本子客户':'本客户及其子客户'}}关联的新咨询中，取最早一条已登记有效客户经理的记录。若没有，再采用档案中已核实的客户经理。</p>
          <p v-if="data.source==='account'">当前负责人已单独关联公司员工账号。系统不会凭历史姓名或客户联系人姓名推断归属。</p>
          <p v-else-if="data.source==='consultation'">以后如能通过{{subClientId?'项目统计或手动指定':'项目统计、手动指定或子客户汇入'}}确定主负责人，系统将优先采用该结果。</p>
          <p v-else-if="!data.primaries.length">关联的新咨询和已核实的档案中均未找到可用的客户经理。可在「调整主负责人」中手动指定。</p>
          <p v-if="data.missing_projects">有 {{data.missing_projects}} 个项目未登记客户经理，不计入排名。系统不会将主负责人自动填入这些项目。</p>
          <div v-for="person in data.primaries" :key="person.key" class="primary-person"><strong>{{person.name}}</strong><span v-if="person.sub_clients?.length">由子客户汇入：{{person.sub_clients.join('、')}}</span></div>
          <el-alert v-if="!data.storage_ready" title="主负责人记录表尚未初始化，暂时仅展示自动统计结果。" type="warning" :closable="false"/>
          <div class="primary-toolbar"><el-button :disabled="!canWrite||!data.storage_ready" @click="open('adjust')">调整主负责人</el-button><el-button :disabled="!canWrite||!canTransfer||!data.storage_ready||!data.base_primaries.length" @click="open('handover')">交接及转交项目</el-button><el-button :disabled="!canWrite||!data.storage_ready||data.source!=='manual'" @click="open('auto')">恢复自动统计</el-button><el-button @click="load">刷新</el-button></div>
          <p><template v-if="!subClientId">移除汇入人员只影响本客户名单，子客户自身及项目登记经理不变。恢复自动统计后重新汇入。</template>交接可同时转交所选未结束项目。</p>
          <el-table :data="data.ranking" border size="small" max-height="300"><el-table-column prop="name" label="项目登记客户经理" min-width="160"/><el-table-column prop="count" label="项目数" width="90" sortable/><el-table-column v-for="(label,key) in modules" :key="key" :label="label" width="80"><template #default="{row}">{{row.modules[key]||0}}</template></el-table-column></el-table>
          <template v-if="!subClientId&&data.children?.length">
            <h4>子客户主负责客户经理</h4>
            <el-table :data="data.children" border size="small" max-height="360">
              <el-table-column prop="name" label="子客户" min-width="180"/>
              <el-table-column label="主负责人" min-width="180"><template #default="{row}">{{names(row.primaries)}}</template></el-table-column>
              <el-table-column label="主负责人来源" min-width="215"><template #default="{row}">{{sourceLabel(row)}}</template></el-table-column>
              <el-table-column prop="project_count" label="项目数" width="85"/>
              <el-table-column label="操作" width="110"><template #default="{row}"><el-button link type="primary" @click="child=row">查看／调整</el-button></template></el-table-column>
            </el-table>
          </template>
          <h4>调整与交接记录</h4><el-table :data="history.items" border size="small" max-height="300"><el-table-column prop="revision" label="版本" width="65"/><el-table-column label="方式" width="100"><template #default="{row}">{{actions[row.action]}}</template></el-table-column><el-table-column label="原负责人" min-width="150"><template #default="{row}">{{names(row.previous_managers)}}</template></el-table-column><el-table-column label="新负责人" min-width="150"><template #default="{row}">{{row.action==='auto'?'自动统计':names(row.new_managers)}}</template></el-table-column><el-table-column prop="reason" label="原因" min-width="180" show-overflow-tooltip/><el-table-column prop="actor_name" label="操作人" width="110"/><el-table-column label="时间" min-width="165"><template #default="{row}">{{formatBusinessDateTime(row.changed_at)}}</template></el-table-column><el-table-column label="转交项目" width="110"><template #default="{row}"><el-popover trigger="click" placement="left" :width="760" title="本次转交项目"><template #reference><el-button link>{{row.projects.length}} 项</el-button></template><div class="history-projects"><el-descriptions v-for="item in row.projects" :key="item.module+item.id" :column="2" border size="small"><el-descriptions-item label="项目">{{item.order_no}} · {{item.project_name}}</el-descriptions-item><el-descriptions-item label="原登记客户经理">{{item.manager_name||'-'}}</el-descriptions-item></el-descriptions><span v-if="!row.projects.length">未转交项目</span></div></el-popover></template></el-table-column></el-table>
          <el-pagination v-model:current-page="historyPage" v-model:page-size="historySize" :page-sizes="[10,20,50]" layout="total,sizes,prev,pager,next" :total="history.total" @change="loadHistory"/>
        </template>
      </details>
    </template>
    <DraggableFormDialog v-if="child" model-value title="子客户 · 销售/客户经理与交接" width="min(1120px, calc(100vw - 32px))" top="5vh" append-to-body @update:model-value="child=null;load()"><CustomerPrimaryManagers :client-id="clientId" :sub-client-id="child.owner_id" :can-write="canWrite" @saved="load"/><template #footer><el-button @click="child=null;load()">关闭</el-button></template></DraggableFormDialog>
    <DraggableFormDialog v-model="editing" :title="actions[draft.action]" help-scope="local" width="min(1050px, calc(100vw - 32px))" top="5vh" class="primary-manager-edit-dialog" append-to-body :close-on-click-modal="false" :before-close="beforeClose">
      <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldKeyword" :title="actions[draft.action]" :fetch-suggestions="suggestions" @select="locateField" @clear="clearField"/></template>
      <div ref="editBody"><AppForm ref="editForm" :model="draft" label-position="top" data-auto-draft="off" :disabled="saving">
        <el-form-item v-if="draft.action==='adjust'" label="主负责客户经理（可多选）" prop="manager_ids" :rules="[{required:true,type:'array',min:1,message:'请选择主负责人',trigger:'change'}]"><el-select v-model="draft.manager_ids" multiple filterable style="width:100%"><el-option v-for="person in data?.people||[]" :key="person.id" :value="person.id" :label="person.name+'（'+person.username+'）'+inheritedLabel(person.id)"/></el-select></el-form-item>
        <template v-if="draft.action==='handover'"><el-form-item label="交接人" prop="source_key" :rules="[{required:true,message:'请选择交接人'}]"><el-select v-model="draft.source_key" @change="projectTable?.clearSelection()"><el-option v-for="person in data?.base_primaries||[]" :key="person.key" :value="person.key" :label="person.name"/></el-select></el-form-item><el-form-item label="接收人" prop="manager_id" :rules="[{required:true,message:'请选择接收人'}]"><el-select v-model="draft.manager_id" filterable><el-option v-for="person in data?.people||[]" :key="person.id" :value="person.id" :label="person.name+'（'+person.username+'）'" :disabled="person.id===draft.source_key"/></el-select></el-form-item></template>
        <el-form-item label="原因" prop="reason" :rules="[{required:true,whitespace:true,message:'请填写原因',trigger:'blur'}]"><el-input v-model="draft.reason" type="textarea" :rows="3" maxlength="500" show-word-limit/></el-form-item>
        <template v-if="draft.action==='handover'"><p>勾选要转交的未结束项目（已选 {{selected.length}} 项）。只允许转交当前交接人登记的项目；未勾选及已结束项目保持原经理。</p><el-input v-model="projectKeyword" clearable placeholder="搜索订单号、项目名称"/><el-table ref="projectTable" v-loading="projectsLoading" :data="projectPageRows" :row-key="row=>row.module+':'+row.id" border max-height="380" @selection-change="selected=$event"><el-table-column type="selection" reserve-selection width="45" :selectable="row=>row.manager_key===draft.source_key"/><el-table-column label="类型" width="80"><template #default="{row}">{{modules[row.module]}}</template></el-table-column><el-table-column prop="order_no" label="订单号" min-width="160"/><el-table-column prop="project_name" label="项目名称" min-width="200"/><el-table-column prop="manager_name" label="登记客户经理" width="130"/><el-table-column label="状态" width="130"><template #default="{row}">{{getProjectStatusLabel(row.module,row.status)}}</template></el-table-column></el-table><el-pagination v-model:current-page="projectPage" v-model:page-size="projectSize" :page-sizes="[10,20,50]" layout="total,sizes,prev,pager,next" :total="filteredProjects.length"/></template>
        <el-alert v-if="saveError" :title="saveError" type="error" :closable="false"><el-button v-if="draft.action==='handover'&&!projectsLoaded" link @click="loadProjects">重新加载项目</el-button></el-alert>
      </AppForm></div>
      <template #footer><el-button :disabled="saving" @click="closeEdit">取消</el-button><el-button type="primary" :loading="saving" :disabled="projectsLoading||(draft.action==='handover'&&!projectsLoaded)" @click="submit">{{draft.action==='handover'?'确认交接并转交所选项目':'保存'}}</el-button></template>
    </DraggableFormDialog>
  </div>
</template>
<script setup>
import {computed,onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import api from '@/api'
import AppForm from './AppForm.vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import ReadonlyField from './ReadonlyField.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {hasPermission} from '@/utils/permission'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {formatBusinessDateTime} from '@/utils/dateTime'
import {getProjectStatusLabel} from '@/utils/projectStatus'
import {matchesSearchFields} from '@/utils/searchMatching'
const props=defineProps({clientId:String,subClientId:String,canWrite:Boolean}),emit=defineEmits(['saved'])
const data=ref(null),error=ref(''),loading=ref(false),child=ref(null),history=ref({items:[],total:0}),historyPage=ref(1),historySize=ref(20)
const modules={translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'},actions={adjust:'调整主负责人',handover:'交接主负责人及项目',auto:'恢复自动统计'}
const canTransfer=hasPermission('projects:write'),names=items=>(items||[]).map(person=>person.name).join('、')||'未确定'
function sourceLabel(info){
  if(info.source==='manual')return '已手动指定'
  if(info.source==='account')return '档案已核实的客户经理'
  if(info.source==='consultation')return ['新咨询带入',info.consultation_code?.trim()].filter(Boolean).join(' · ')
  if(!info.primaries?.length)return '暂无主负责人'
  return info.base_primaries?.length===0?'由子客户汇入':'按项目数量自动统计'
}
function inheritedLabel(id){const sources=(data.value?.children||[]).filter(child=>child.primaries.some(person=>person.id===id)).map(child=>child.name);return sources.length?' · 子客户汇入：'+sources.join('、'):''}
const endpoint=computed(()=>`/clients/primary-managers/${props.subClientId?'sub_client':'client'}/${props.subClientId||props.clientId}`)
let controller,sequence=0,historyController,historySequence=0
async function loadHistory(){historyController?.abort();const request=historyController=new AbortController(),seq=++historySequence;try{const result=await api.get(endpoint.value+'/history',{params:{skip:(historyPage.value-1)*historySize.value,limit:historySize.value},signal:request.signal});if(seq===historySequence)history.value=result}catch(e){if(seq===historySequence&&!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'记录加载失败')}}
async function load(){controller?.abort();const request=controller=new AbortController(),seq=++sequence;if(!props.clientId)return;loading.value=true;error.value='';try{const result=await api.get(endpoint.value,{signal:request.signal});if(seq===sequence){data.value=result;await loadHistory()}}catch(e){if(seq===sequence&&!request.signal.aborted)error.value=getLocalizedErrorMessage(e,'主负责人加载失败')}finally{if(seq===sequence)loading.value=false}}
watch(()=>[props.clientId,props.subClientId],()=>{data.value=null;historyPage.value=1;void load()},{immediate:true})
const editing=ref(false),editBody=ref(),editForm=ref(),saving=ref(false),saveError=ref(''),projectsLoading=ref(false),projectsLoaded=ref(false),projects=ref([]),projectTable=ref(),selected=ref([]),projectKeyword=ref(''),projectPage=ref(1),projectSize=ref(20)
const draft=reactive({action:'adjust',manager_ids:[],manager_id:'',source_key:'',reason:''})
const filteredProjects=computed(()=>projects.value.filter(row=>matchesSearchFields([row.order_no,row.project_name],projectKeyword.value)))
const projectPageRows=computed(()=>filteredProjects.value.slice((projectPage.value-1)*projectSize.value,projectPage.value*projectSize.value))
watch(projectKeyword,()=>projectPage.value=1)
const {fieldSearchRef,fieldSearchKeyword:fieldKeyword,fetchFieldSuggestions:suggestions,locateDialogField:locateField,clearFieldSearch:clearField}=useDialogFieldSearch(editBody)
let baseline='',projectController
async function open(action){Object.assign(draft,{action,manager_ids:(action==='adjust'?data.value.primaries:data.value.base_primaries).map(person=>person.id).filter(Boolean),manager_id:'',source_key:data.value.base_primaries[0]?.key||'',reason:''});selected.value=[];projects.value=[];projectKeyword.value='';projectPage.value=1;saveError.value='';clearField();baseline=JSON.stringify(draft);editing.value=true;if(action==='handover')await loadProjects()}
async function loadProjects(){projectController?.abort();const request=projectController=new AbortController();projectsLoading.value=true;projectsLoaded.value=false;saveError.value='';try{const result=await api.get(endpoint.value+'/projects',{signal:request.signal});if(!request.signal.aborted){projects.value=result.items||[];projectsLoaded.value=true}}catch(e){if(!request.signal.aborted)saveError.value=getLocalizedErrorMessage(e,'交接项目加载失败')}finally{if(!request.signal.aborted)projectsLoading.value=false}}
async function beforeClose(done){if(saving.value)return;if(JSON.stringify(draft)!==baseline||selected.value.length){try{await ElMessageBox.confirm('交接或调整尚未保存，是否放弃？','关闭窗口',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'})}catch{return}}projectController?.abort();done()}
function closeEdit(){void beforeClose(()=>editing.value=false)}
async function submit(){if(saving.value||projectsLoading.value||(draft.action==='handover'&&!projectsLoaded.value)||!await editForm.value.validate().catch(()=>false))return;try{await ElMessageBox.confirm(draft.action==='handover'?`将 ${data.value.base_primaries.find(person=>person.key===draft.source_key)?.name||''} 的主负责关系交接给 ${data.value.people.find(person=>person.id===draft.manager_id)?.name||''}，同时转交勾选的 ${selected.value.length} 个未结束项目？`:'确认保存本次主负责人设置？','确认操作',{confirmButtonText:'确认并记录',cancelButtonText:'取消'})}catch{return}saving.value=true;saveError.value='';try{await api.post(endpoint.value,{...draft,manager_id:draft.manager_id||null,revision:data.value.revision,expected_primary_keys:data.value.primaries.map(person=>person.key),projects:draft.action==='handover'?selected.value.map(row=>({module:row.module,id:row.id})):[]});editing.value=false;await load();emit('saved');window.dispatchEvent(new CustomEvent('client-primary-manager-saved'));ElMessage.success('主负责人及所选交接项目已保存')}catch(e){saveError.value=getLocalizedErrorMessage(e,'保存失败，请重新加载后重试')}finally{saving.value=false}}
onBeforeUnmount(()=>{sequence++;historySequence++;controller?.abort();historyController?.abort();projectController?.abort()})
</script>
<style scoped>
.responsibility-card{border:1px solid var(--el-border-color);border-radius:8px;padding:16px;margin-bottom:16px}.responsibility-card>summary{cursor:pointer;font-size:18px;font-weight:600;color:var(--el-text-color-primary)}.responsibility-card[open]>summary{margin-bottom:14px}.primary-heading,.primary-toolbar,.primary-person{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}.primary-person span,p{font-size:13px;color:var(--el-text-color-secondary)}.history-projects{max-height:560px;overflow:auto}.el-pagination{margin-top:12px}
</style>
<style>.primary-manager-edit-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.primary-manager-edit-dialog>.el-dialog__body{flex:1;min-height:0;overflow:auto}.primary-manager-edit-dialog>.el-dialog__header,.primary-manager-edit-dialog>.el-dialog__footer{flex:none}.primary-manager-edit-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color);background:var(--el-fill-color-light)}</style>
