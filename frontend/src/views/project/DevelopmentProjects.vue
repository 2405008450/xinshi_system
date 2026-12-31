<template>
  <el-card class="common-page-card viewport-list-card compact-list-card">
    <template #header>
      <div class="card-header">
        <strong>开发/AI项目</strong>
        <div class="header-actions">
          <el-button @click="statistics=true">项目统计</el-button>
          <TableColumnSettings settings-key="development-projects" v-model="selectedKeys" :columns="columns" :column-count="2" @reset="resetColumns"/>
          <BatchDeleteToolbar v-if="canWrite" :active="deleteMode" :selected-count="selectedRows.length" :loading="deleting" @enter="enterDeleteMode" @exit="exitDeleteMode" @confirm="confirmBatchDelete"/>
          <el-button v-if="canWrite && !deleteMode" type="primary" @click="open()">新增开发/AI项目</el-button>
        </div>
      </div>
    </template>
    <div class="filters">
      <el-input v-model="keyword" style="width:305px" placeholder="订单号、客户名称、项目名称或子类型" clearable @input="debounce" @keyup.enter="query"/>
      <el-select v-model="status" style="width:140px" placeholder="项目状态" clearable @change="query">
        <el-option v-for="v in options.statuses" :key="v" :value="v"/>
      </el-select>
      <el-button type="primary" @click="query">查询</el-button>
      <el-button @click="reset">重置</el-button>
      <el-popover v-model:visible="showFilters" title="开发/AI项目高级筛选" trigger="click" placement="bottom-end" width="min(760px, calc(100vw - 32px))">
        <template #reference><el-button>高级筛选（{{count}}）</el-button></template>
        <div ref="filterPanel" class="advanced">
          <AppForm :model="advanced" label-position="top" data-auto-draft="off">
            <div class="grid">
              <el-form-item label="项目子类型">
                <el-select v-model="advanced.project_subtype" :append-to="filterPanel?.closest('.el-popover')" clearable @change="query"><el-option v-for="v in options.types" :key="v" :value="v"/></el-select>
              </el-form-item>
              <el-form-item v-for="r in roles" :key="r.key" :label="r.label">
                <el-select v-model="advanced[r.field]" :append-to="filterPanel?.closest('.el-popover')" :multiple="r.multiple" filterable clearable collapse-tags collapse-tags-tooltip @change="query">
                  <el-option v-for="p in options.people" :key="p.id" :label="p.name" :value="p.id"/>
                </el-select>
              </el-form-item>
              <el-form-item v-for="d in dates" :key="d.key" :label="d.label">
                <el-date-picker v-model="advanced[d.param]" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" @change="query"/>
              </el-form-item>
            </div>
          </AppForm>
          <el-button @click="advanced={};query()">清空高级条件</el-button>
          <el-button @click="showFilters=false">关闭</el-button>
        </div>
      </el-popover>
    </div>
    <el-table ref="tableRef" v-loading="loading" :data="rows" row-key="id" border stripe height="100%" @selection-change="handleDeleteSelectionChange">
      <el-table-column v-if="deleteMode" type="selection" width="46" fixed/>
      <el-table-column type="index" label="序号" width="65" fixed :index="i=>offset()+i+1"/>
      <OrderedTableColumns settings-key="development-projects">
        <el-table-column v-for="c in visible" :key="c.key" :prop="c.key" :label="c.label" :min-width="c.width" show-overflow-tooltip>
          <template #default="{row}">
            <el-button v-if="c.key==='progress' && canWrite && !deleteMode" link type="primary" @click="open(row,true)">{{summary(row)}}</el-button>
            <el-tag v-else-if="c.key==='project_status'" :type="row.project_status==='已交付'?'success':'info'">{{row.project_status}}</el-tag>
            <template v-else>{{display(row,c.key)}}</template>
          </template>
        </el-table-column>
      </OrderedTableColumns>
      <el-table-column fixed="right" label="详情" width="92">
        <template #default="{row}">
          <el-popover trigger="click" placement="left" :width="760" title="开发/AI项目详情">
            <template #reference><el-button link type="primary">查看详情</el-button></template>
            <div class="details">
              <ProjectClientManagerHistory project-type="development" :project-id="row.id"/>
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item v-for="c in columns" :key="c.key" :label="c.label">{{display(row,c.key)}}</el-descriptions-item>
              </el-descriptions>
              <ProgressHistory :entries="row.progress"/>
            </div>
          </el-popover>
        </template>
      </el-table-column>
      <el-table-column v-if="canWrite&&!deleteMode" fixed="right" label="操作" width="164">
        <template #default="{row}">
          <el-button link type="primary" @click="open(row)">编辑</el-button>
          <el-button link type="primary" @click="open(row,true)">跟进</el-button>
          <el-button link type="primary" @click="financeRow=row">财务</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.limit" :total="pagination.total" :page-sizes="[10,20,50]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="query"/>
    <BusinessFinance v-if="financeRow" editor-only module-override="development" :editor-row="financeRow" @editor-closed="financeRow=null"/>
    <ProjectStatisticsDialog v-model="statistics" module="development"/>
    <DraggableFormDialog v-model="editing" class="development-editor" width="min(920px, calc(100vw - 32px))" top="5vh" destroy-on-close :close-on-click-modal="false">
      <template #header>
        <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="current?'编辑开发/AI项目':'新增开发/AI项目'" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch">
          <template #tools><ProjectConsultationLinkBar v-if="current" project-type="development" :project-id="current.id" @linked="load" @unlinked="load"/></template>
        </DialogFieldSearchHeader>
      </template>
      <div ref="body">
        <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" data-auto-draft="off">
          <div class="grid">
            <el-form-item label="订单号"><ReadonlyField source="auto" :model-value="current?.order_no" placeholder="保存后自动生成"/></el-form-item>
            <el-form-item label="项目状态" prop="project_status"><el-select v-model="form.project_status"><el-option v-for="v in options.statuses" :key="v" :value="v"/></el-select></el-form-item>
            <el-form-item label="客户简称 / 全称" prop="client_id">
              <div class="client">
                <ClientFullNameInput v-model="clientName" existing-only include-sub-clients :client-id="form.client_id" @select="choose"/>
                <el-button v-if="form.client_id" link type="primary" @click="choose({})">重选</el-button>
              </div>
            </el-form-item>
            <el-form-item label="项目名称" prop="project_name"><el-input v-model="form.project_name" maxlength="255"/></el-form-item>
            <el-form-item label="项目子类型" prop="project_subtype"><el-select v-model="form.project_subtype"><el-option v-for="v in options.types" :key="v" :value="v"/></el-select></el-form-item>
            <el-form-item v-for="r in roles" :key="r.key" :label="r.label" :prop="r.field">
              <el-select v-model="form[r.field]" :multiple="r.multiple" filterable clearable>
                <el-option v-for="p in options.people" :key="p.id" :label="p.name" :value="p.id">{{p.name}} · {{p.departments.join(' / ') || p.username}}</el-option>
              </el-select>
            </el-form-item>
            <el-form-item v-if="current && form.client_manager_id!==current.client_manager_id" label="客户经理调整原因" prop="manager_reason">
              <el-input v-model="form.manager_reason" maxlength="500"/>
            </el-form-item>
            <el-form-item v-for="d in dates" :key="d.key" :label="d.label" :prop="d.key">
              <el-date-picker v-model="form[d.key]" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" style="width:100%"/>
            </el-form-item>
          </div>
          <div class="grid">
            <ProjectContractFields module="development" :client-id="form.client_id" :project-id="current?.id" v-model:path="form.contract_path" v-model:files="form.contract_files" @uploading-change="uploading=$event"/>
          </div>
          <ProjectCustomerRequirements module="development" :project="{id:current?.id,clientId:form.client_id,remarks:form.remarks}" @apply="values=>Object.assign(form,values)"/>
          <el-form-item label="需求说明 / 备注"  prop="remarks"><el-input v-model="form.remarks" type="textarea" :rows="3" maxlength="10000"/></el-form-item>
          <el-divider content-position="left">具体任务与进度</el-divider>
          <el-switch v-model="tracking" active-text="新增进度记录"/>
          <template v-if="tracking">
            <div class="grid">
              <el-form-item label="具体任务" prop="update.task">
                <el-autocomplete v-model="form.update.task" :fetch-suggestions="suggestTasks" maxlength="255" clearable style="width:100%" placeholder="选择已有任务或输入新任务" @select="selectTask" @change="selectTask"/>
              </el-form-item>
              <el-form-item label="进度（%）" prop="update.percentage"><el-input-number v-model="form.update.percentage" :min="0" :max="100" :precision="0"/></el-form-item>
            </div>
            <el-form-item label="具体进度" prop="update.content"><el-input v-model="form.update.content" type="textarea" :rows="3" maxlength="30000"/></el-form-item>
            <el-form-item label="修改原因" prop="update.reason"><el-input v-model="form.update.reason" placeholder="回退进度时请说明原因" maxlength="3000"/></el-form-item>
          </template>
          <ProgressHistory :entries="current?.progress || []"/>
        </AppForm>
      </div>
      <template #footer><el-button @click="editing=false">取消</el-button><el-button type="primary" :loading="saving" :disabled="uploading" @click="save">保存</el-button></template>
    </DraggableFormDialog>
  </el-card>
</template>

<script setup>
import {defineAsyncComponent, computed, h, onBeforeUnmount, onMounted, reactive, ref} from 'vue'
import {ElMessage} from 'element-plus'
import api from '@/api'
import ProjectStatisticsDialog from '@/components/common/ProjectStatisticsDialog.vue'
import {useRoute} from 'vue-router'
const BusinessFinance=defineAsyncComponent(()=>import('./BusinessFinance.vue'))
const financeRow=ref()
const route=useRoute(),statistics=ref(false)
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
import {hasPermission} from '@/utils/permission'
import {businessDateTimeInputValue as inputTime, formatBusinessDateTimeMinute as time} from '@/utils/dateTime'
import {useBatchDelete} from '@/composables/useBatchDelete'
import {useTableColumns} from '@/composables/useTableColumns'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import OrderedTableColumns from '@/components/common/OrderedTableColumns.vue'
import TableColumnSettings from '@/components/common/TableColumnSettings.vue'
import BatchDeleteToolbar from '@/components/common/BatchDeleteToolbar.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import ProjectContractFields from '@/components/common/ProjectContractFields.vue'
import ProjectCustomerRequirements from '@/components/common/ProjectCustomerRequirements.vue'
import {matchesSearch} from '@/utils/searchMatching'
import ProjectClientManagerHistory from '@/components/common/ProjectClientManagerHistory.vue'
import ClientFullNameInput from '@/components/common/ClientFullNameInput.vue'
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import ProjectConsultationLinkBar from '@/components/consultation/ProjectConsultationLinkBar.vue'

const root='/development-projects',canWrite=hasPermission('projects:write')
const roles=[
  {key:'client_manager',label:'客户经理',field:'client_manager_id',multiple:false},
  {key:'project_manager',label:'项目经理',field:'project_manager_ids',multiple:true},
  {key:'assignee',label:'任务承担人',field:'assignee_ids',multiple:true}
]
const dates=[{key:'customer_consultation_time',param:'demand',label:'需求时间'},{key:'delivery_time',param:'delivery',label:'交付时间'}]
const columns=[
  {key:'order_no',label:'订单号',width:155},{key:'client_short_name',label:'客户简称'},
  ...roles.slice(0,2),{key:'project_name',label:'项目名称',width:215},{key:'project_subtype',label:'项目子类型',width:170},
  ...dates.map(d=>({...d,width:190})),roles[2],{key:'project_status',label:'项目状态'},{key:'progress',label:'进度跟踪',width:195},
  {key:'client_name',label:'客户全称'},{key:'sub_client_name',label:'子客户'},{key:'remarks',label:'需求说明 / 备注'},
  {key:'created_at',label:'创建时间'},{key:'updated_at',label:'更新时间'}
].map(c=>({width:130,...c}))
const {selectedKeys,isVisible,reset:resetColumns}=useTableColumns('development-projects',columns,columns.slice(0,11).map(c=>c.key))
const visible=computed(()=>columns.filter(c=>isVisible(c.key)))
function summary(row){
  const last=row.progress.at(-1)
  return last?last.task+' · '+last.percentage+'%':'暂无进度'
}
function display(row,key){
  if(key==='progress')return summary(row)
  return /(_time|_at)$/.test(key)?time(row[key]):row[key]||'-'
}
function ProgressHistory({entries}){
  return h('div',{class:'dp-history'},[...entries].reverse().map(x=>h('article',[
    h('strong',x.task+' · '+x.percentage+'%'),h('small',time(x.at)+' · '+x.actor),
    h('div',x.content),x.reason?h('div','修改原因：'+x.reason):null
  ])))
}

const filterPanel=ref()
const tableRef=ref(),rows=ref([]),options=ref({people:[],types:[],statuses:[]}),pagination=reactive({page:1,limit:20,total:0})
const keyword=ref(''),status=ref(''),advanced=ref({}),showFilters=ref(false),loading=ref(false)
const count=computed(()=>Object.values(advanced.value).filter(v=>v?.length).length)
const offset=()=>(pagination.page-1)*pagination.limit
const {deleteMode,deleting,selectedRows,enterDeleteMode,exitDeleteMode,handleDeleteSelectionChange,confirmBatchDelete}=useBatchDelete({
  rows,tableRef,pagination,entityName:'开发/AI项目',reload:load,deleteRow:r=>api.delete(root+'/'+r.id,{params:{revision:r.revision}})
})
let timer,seq=0,controller
function debounce(v){
  clearTimeout(timer)
  if(!v.trim())return query()
  timer=setTimeout(query,400)
}
function query(){pagination.page=1;load()}
function reset(){keyword.value='';status.value='';advanced.value={};query()}
async function load(){
  clearTimeout(timer)
  const id=++seq
  controller?.abort()
  controller=new AbortController()
  loading.value=true
  const params={keyword:keyword.value,project_status:status.value||undefined,skip:offset(),limit:pagination.limit}
  for(const [key,v] of Object.entries(advanced.value)){
    if(key.endsWith('_ids')) {
      if(v?.length)params[key]=v.join(',')
    } else if(Array.isArray(v))[params[key+'_from'],params[key+'_to']]=v
    else if(v)params[key]=v
  }
  try{
    const data=await api.get(root,{params,signal:controller.signal})
    if(id===seq){rows.value=data.items;pagination.total=data.total}
  }catch(e){if(id===seq&&e.code!=='ERR_CANCELED')ElMessage.error(getLocalizedErrorMessage(e,'项目查询失败'))}
  finally{if(id===seq)loading.value=false}
}
onMounted(async()=>{
  load()
  try{
    options.value=await api.get(root+'/options')
    if(route.query.projectId){
      const row=await api.get(root+'/'+encodeURIComponent(route.query.projectId))
      keyword.value=row.order_no
      query()
      if(canWrite&&route.query.openEditor==='1')open(row)
    }
  }
  catch(e){ElMessage.error(getLocalizedErrorMessage(e,'人员与项目选项加载失败'))}
})
onBeforeUnmount(()=>{seq++;controller?.abort();clearTimeout(timer)})

const uploading=ref(false),editing=ref(false),current=ref(),form=ref({}),clientName=ref(''),tracking=ref(false),body=ref(),formRef=ref(),saving=ref(false)
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
const tasks=computed(()=>[...new Set(current.value?.progress.map(x=>x.task))])
const lastTask=()=>current.value?.progress.findLast(x=>x.task===form.value.update.task)
function suggestTasks(query,done){
  done(tasks.value.filter(value=>matchesSearch(value,query)).map(value=>({value})))
}
function selectTask(){form.value.update.percentage=lastTask()?.percentage||0}
function choose(item){
  form.value.client_id=item.parent_client_id||item.id
  form.value.sub_client_id=item.sub_client_id||null
  clientName.value=[item.client_short_name,item.client_name].filter(Boolean).join(' · ')
}
function open(row,follow=false){
  clearFieldSearch()
  uploading.value=false
  current.value=row
  tracking.value=follow
  clientName.value=row?[row.client_short_name,row.sub_client_name,row.client_name].filter(Boolean).join(' · '):''
  form.value={revision:row?.revision||0,client_id:row?.client_id,sub_client_id:row?.sub_client_id,
    project_status:row?.project_status||'待启动',project_name:row?.project_name||'',project_subtype:row?.project_subtype,
    customer_consultation_time:inputTime(row?.customer_consultation_time),delivery_time:row?inputTime(row.delivery_time):'',
    contract_path:row?.contract_path||'',contract_files:[...(row?.contract_files||[])],
    manager_reason:'',remarks:row?.remarks||'',update:{task:row?.progress.at(-1)?.task||'',percentage:0,content:'',reason:''}}
  for(const r of roles){
    const first=row?.[r.key+'_id']
    form.value[r.field]=r.multiple ? [...(row?.[r.field] ?? (first?[first]:[]))] : first
  }
  selectTask()
  editing.value=true
}
const required=message=>({required:true,message,trigger:'change'})
const rules=computed(()=>({
  manager_reason:{...required('请填写客户经理调整原因'),whitespace:true},
  client_id:required('请选择已有客户'),project_name:{...required('请输入项目名称'),whitespace:true},
  project_subtype:required('请选择项目子类型'),project_status:required('请选择状态'),
  ...Object.fromEntries(roles.map(r=>[r.field,required('请选择'+r.label)])),
  customer_consultation_time:required('请选择需求时间'),
  delivery_time:[required('请选择交付时间'),{validator:(_,v,done)=>done(v<form.value.customer_consultation_time?new Error('交付时间不能早于需求时间'):undefined)}],
  ...(tracking.value?{'update.task':required('请填写任务'),'update.percentage':required('请填写进度'),
    'update.content':{...required('请填写具体进度'),whitespace:true},
    'update.reason':{required:form.value.update.percentage<lastTask()?.percentage,whitespace:true,message:'回退进度请填写原因'}}:{})
}))
async function save(){
  if(uploading.value||saving.value||!await formRef.value.validate().catch(()=>false))return
  saving.value=true
  const data={...form.value,update:tracking.value?form.value.update:null}
  for(const d of dates)data[d.key]=data[d.key].replace(' ','T')+'+08:00'
  try{
    if(current.value)await api.put(root+'/'+current.value.id,data)
    else await api.post(root,data)
    editing.value=false
    ElMessage.success('项目已保存')
    query()
  }catch(e){ElMessage.error(getLocalizedErrorMessage(e,'项目保存失败'))}
  finally{saving.value=false}
}
</script>

<style scoped>
.filters,.client{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
.client{width:100%;flex-wrap:nowrap;margin:0}
.filters :deep(.el-button){margin:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:0 20px}
.advanced,.details{max-height:min(560px,calc(100vh - 120px));overflow-y:auto;overflow-wrap:anywhere;white-space:pre-wrap}
</style>
<style>
.el-dialog.draggable-form-dialog.development-editor:not(.is-maximized){
  display:flex;flex-direction:column;max-width:calc(100vw - 32px)!important;max-height:90vh!important;overflow:hidden
}
.development-editor .el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.development-editor .el-dialog__header,.development-editor .el-dialog__footer{flex:none}
.development-editor .el-dialog__footer{border-top:1px solid var(--el-border-color);padding-top:12px}
.dp-history article{padding:12px 8px;white-space:pre-wrap;overflow-wrap:anywhere;border-bottom:1px solid var(--el-border-color)}
.dp-history small{margin-left:16px;color:var(--el-text-color-secondary)}
</style>
