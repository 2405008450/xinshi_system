<template>
  <section v-loading="loading" class="home-office-panel">
    <header><div><strong>{{admin?'公司居家办公申请':'居家办公申请'}}</strong><el-tag type="info">审批：待开发</el-tag></div><div><HomeOfficeRestrictionSettings v-if="data.can_manage_restrictions" :editable="desktop" /><AttendanceRulesPopover /><el-button :disabled="saving" @click="load">刷新</el-button></div></header>
    <p>普通居家：入职满6个月自动获资格，满3个月可申请资格；自然月最多16小时：可拆分8小时按2+2+4或4+4申请，2小时最多2次；另外8小时须整段申请。季度4天、半年8天、年度最多12天（8小时折算1天），任一额度用满即不能申请。公司要求的居家加班单独打卡、不占普通居家额度；审批待开发。</p><p v-if="!desktop">手机端可查看记录；排班考勤仅请假和延迟上班申请支持手机操作，其他操作请使用电脑端。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <HomeOvertimePanel v-if="!admin" />
    <template v-if="admin"><h4>{{data.year}}年已居家天数补录</h4><CollapsibleHint><p>仅补录普通居家的系统外历史时长，不计公司要求居家加班，不要重复计入下方系统申请。可登记0天；未补录时本人不能申请。今年年度占用＝补录＋系统内待审批及已批准申请。历史数据超过额度时据实记录，禁止新增申请。</p></CollapsibleHint>
      <DepartmentPagedList :items="data.usage_people||[]" :grouped="admin" v-slot="{rows}"><el-table :data="rows" border><el-table-column prop="name" label="人员" min-width="120" /><el-table-column label="补录已居家" min-width="120"><template #default="{row}">{{row.manual_used_days??'待补录'}}</template></el-table-column><el-table-column prop="system_used_days" label="系统申请" width="105" /><el-table-column prop="annual_used" label="年度已用" width="105" /><el-table-column prop="annual_limit" label="年度上限" width="105" /><el-table-column label="剩余额度" width="110"><template #default="{row}">{{Math.max(0,row.annual_limit-row.annual_used)}}天</template></el-table-column><el-table-column label="详情" width="100" fixed="right"><template #default="{row}"><el-popover title="居家办公记录" trigger="click" placement="left" :width="760"><template #reference><el-button link type="primary">查看详情</el-button></template><div class="usage-history"><h4>{{row.name}} · 补录记录</h4><el-descriptions :column="2" border size="small"><el-descriptions-item label="年度">{{data.year}}</el-descriptions-item><el-descriptions-item label="年度占用">{{row.annual_used}}天</el-descriptions-item></el-descriptions><p v-if="!row.history?.length">尚未补录</p><p v-for="(entry,index) in row.history||[]" :key="index">{{entry.actor_name}} · {{formatBusinessDateTime(entry.at)}}：{{entry.before??'未登记'}} → {{entry.after}}天。{{monthlySummary(entry.monthly_hours)}} {{entry.note}}</p></div></el-popover></template></el-table-column><el-table-column label="操作" width="100" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="!desktop" @click="editUsage(row)">补录 / 修改</el-button></template></el-table-column></el-table></DepartmentPagedList>
    </template>
    <template v-if="!admin">
      <el-alert v-if="data.application_restriction_message" :title="data.application_restriction_message" type="warning" :closable="false" />
      <el-alert :title="data.qualification_hint||'正在读取居家资格'" :type="data.qualified?'success':'info'" :closable="false" />
      <p>入职时间：{{annualLeaveDateLabel(data.hire_date)}}；满3个月可申请：{{annualLeaveDateLabel(data.qualification_apply_on)}}；满6个月自动获得资格：{{annualLeaveDateLabel(data.automatic_on)}}。</p>
      <div class="home-office-actions"><el-button type="primary" :disabled="!desktop||!data.ready||!data.can_apply_qualification||saving" @click="open('qualification')">申请居家办公资格</el-button><span>批准人：总经理 赵震锋；资格申请理由必填。</span></div>
      <div class="home-office-actions"><span>申请日期</span><el-date-picker v-model="requestedDate" type="date" value-format="YYYY-MM-DD" format="YYYY年MM月DD日" :clearable="false" :disabled="saving" aria-label="居家办公申请日期" /><el-button type="primary" :disabled="!desktop||!data.ready||!data.qualified||!data.quota_available||saving||loading" @click="open('application')">居家办公申请</el-button></div>
      <p>{{requestedDate}} 所属自然周期额度（含待审批申请）：月 {{data.month_hours||0}} / 16小时（2小时已用{{data.two_hour_count||0}}次，可拆分已用{{data.partial_hours||0}}/8小时）；季度 {{data.quarter_used||0}} / 4；半年 {{data.half_used||0}} / 8；年度 {{data.annual_used||0}} / {{data.annual_limit??'-'}}。</p>
      <p>{{requestedDate.slice(0,4)}}年补录已居家：{{data.manual_used_days==null?'待行政与财务部补录':`${data.manual_used_days}天`}}；系统内申请：{{data.system_used_days||0}}天；年度剩余：{{data.annual_remaining??0}}天。按月补录计入对应月、季度、半年和年度额度，未分月天数仅扣年度额度。{{monthlySummary(data.monthly_hours)}}</p>
      <el-alert v-if="data.quota_reduction_days" type="warning" :closable="false"
        :title="`${data.quota_date?.slice(0,4)} 年居家办公额度已调减 ${data.quota_reduction_days} 天`"
        :description="data.quota_reduction_reason" />
      <el-alert v-if="data.limit_message" :title="data.limit_message" type="warning" :closable="false" />
      <CollapsibleHint><p>每次申请2、4或8小时，所选时长必须符合剩余额度及组合；2/4小时当天须有两组上下班打卡，不限定时段。提交后通知行政与财务部。未获批准前，请勿把待审批记录视为已获准居家。</p></CollapsibleHint>
    </template>
    <template v-if="admin"><h4>公司要求居家加班记录（最近500条，不占普通居家额度）</h4><DepartmentPagedList :items="data.company_overtime||[]" :grouped="admin" v-slot="{rows}"><el-table :data="rows" border><el-table-column prop="name" label="人员" min-width="110" /><el-table-column label="日期" min-width="140"><template #default="{row}">{{annualLeaveDateLabel(row.day)}}</template></el-table-column><el-table-column label="上班打卡" min-width="175"><template #default="{row}">{{formatBusinessDateTime(row.check_in)}}</template></el-table-column><el-table-column label="下班打卡" min-width="175"><template #default="{row}">{{formatBusinessDateTime(row.check_out)}}</template></el-table-column><el-table-column prop="invalid_minutes" label="无效分钟" width="100" /><el-table-column prop="invalid_reason" label="扣除说明" min-width="160" show-overflow-tooltip /></el-table></DepartmentPagedList></template>
    <h4>{{admin?'最近500条居家日期申请' :'我的居家日期申请'}}</h4>
    <DepartmentPagedList :items="data.applications||[]" :grouped="admin" v-slot="{rows}"><el-table :data="rows" border><el-table-column v-if="admin" prop="name" label="申请人" min-width="100" /><el-table-column label="申请日期" min-width="150"><template #default="{row}">{{annualLeaveDateLabel(row.requested_date)}}</template></el-table-column><el-table-column label="申请时长" width="110"><template #default="{row}">{{row.hours??8}} 小时</template></el-table-column><el-table-column prop="reason" label="说明" min-width="180" show-overflow-tooltip /><el-table-column label="状态" width="110"><template #default="{row}">{{statusLabel(row.status)}}</template></el-table-column><el-table-column label="提交时间" min-width="170"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column></el-table></DepartmentPagedList>
    <h4>{{admin?'最近500条资格申请':'我的资格申请'}}</h4>
    <DepartmentPagedList :items="data.qualification_requests||[]" :grouped="admin" v-slot="{rows}"><el-table :data="rows" border><el-table-column v-if="admin" prop="name" label="申请人" min-width="100" /><el-table-column prop="reason" label="申请理由" min-width="180" show-overflow-tooltip /><el-table-column label="批准人" min-width="160">总经理 赵震锋</el-table-column><el-table-column label="状态" width="110"><template #default="{row}">{{statusLabel(row.status)}}</template></el-table-column><el-table-column label="提交时间" min-width="170"><template #default="{row}">{{formatBusinessDateTime(row.created_at)}}</template></el-table-column></el-table></DepartmentPagedList>
    <DraggableFormDialog v-model="visible" :title="kind==='qualification'?'申请居家办公资格':'居家办公申请'" append-to-body width="min(720px, calc(100vw - 32px))" top="5vh" :before-close="close" :close-on-click-modal="false">
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item v-if="kind==='application'" label="申请日期"><ReadonlyField :model-value="annualLeaveDateLabel(requestedDate)" source="locked" /></el-form-item>
        <el-form-item v-if="kind==='application'" label="申请时长" prop="minutes"><el-radio-group v-model="form.minutes"><el-radio v-for="minutes in [120,240,480]" :key="minutes" :value="minutes" :disabled="!data.allowed_minutes?.includes(minutes)">{{minutes/60}}小时</el-radio></el-radio-group></el-form-item>
        <el-form-item :label="kind==='qualification'?'申请理由':'申请说明（可选）'" prop="reason"><el-input v-model="form.reason" type="textarea" :rows="4" maxlength="1000" show-word-limit :disabled="saving" /></el-form-item>
        <p>接收部门：行政与财务部。<template v-if="kind==='qualification'">批准人：总经理 赵震锋。</template>审批：待开发。</p>
      </AppForm>
      <el-alert v-if="submitError" :title="submitError" type="error" :closable="false" />
      <template #footer><el-button :disabled="saving" @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="submit">提交并通知行政与财务部</el-button></template>
    </DraggableFormDialog>
    <DraggableFormDialog v-model="usageVisible" :title="usageTitle" class="monthly-usage-dialog" append-to-body destroy-on-close width="min(720px, calc(100vw - 32px))" top="5vh" :close-on-click-modal="false" :before-close="closeUsage">
      <template #header>
        <DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" :title="usageTitle" copyable-title :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" />
      </template>
      <div ref="usageBody">
        <AppForm ref="usageFormRef" :model="usageForm" :rules="usageRules" label-position="top">
          <p>按月填写系统外普通居家小时数，8小时折算1天。无需重复填写系统申请或公司要求的居家加班。全年未居家可直接保存0小时。</p>
          <template v-if="usageTarget?.unallocated_days">
            <el-form-item label="历史未分月天数（仅扣年度额度）" prop="unallocated_days">
              <el-input-number v-model="usageForm.unallocated_days" :min="0" :max="usageTarget.unallocated_days" :precision="0" :disabled="saving" />
            </el-form-item>
            <p>将旧记录拆到各月时，请同步减少上方天数，避免重复计算。</p>
          </template>
          <div class="monthly-hours">
            <el-form-item v-for="month in 12" :key="month" :label="month+'月（小时）'" :prop="'monthly_hours.'+(month-1)">
              <el-input-number v-model="usageForm.monthly_hours[month-1]" :min="0" :max="monthMax(month)" :precision="0" :disabled="saving||month>data.current_month" />
            </el-form-item>
          </div>
          <el-form-item label="补录说明（可选）" prop="note"><el-input v-model="usageForm.note" type="textarea" :rows="2" maxlength="500" :disabled="saving" /></el-form-item>
        </AppForm>
      </div>
      <el-alert v-if="submitError" :title="submitError" type="error" :closable="false" /><template #footer><strong class="usage-total">合计 {{totalHours}} 小时（{{totalHours/8}} 天）</strong><el-button :disabled="saving" @click="usageVisible=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveUsage">保存补录</el-button></template>
    </DraggableFormDialog>
  </section>
</template>
<script setup>
import DialogFieldSearchHeader from '@/components/common/DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {createRequestId} from '@/utils/requestId'
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'
import DepartmentPagedList from '@/components/common/DepartmentPagedList.vue'
import {computed,onMounted,onBeforeUnmount,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {getHomeOffice,getCompanyHomeOffice,applyHomeOfficeQualification,applyHomeOffice,saveHomeOfficeUsage} from '@/api/attendance'
import {annualLeaveDateLabel} from '@/utils/annualLeave'
import {businessDateTimeInputValue,formatBusinessDateTime} from '@/utils/dateTime'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import ReadonlyField from '@/components/common/ReadonlyField.vue'
import AttendanceRulesPopover from '@/components/common/AttendanceRulesPopover.vue'
import {subscribe} from '@/utils/realtimeSocket'
import {chatClientType} from '@/utils/chatDevice'
import HomeOvertimePanel from './HomeOvertimePanel.vue'
import HomeOfficeRestrictionSettings from './HomeOfficeRestrictionSettings.vue'
const props=defineProps({admin:Boolean}),emit=defineEmits(['eligibility']),desktop=chatClientType(navigator)==='desktop'
const requestedDate=ref(businessDateTimeInputValue(new Date()).slice(0,10)),data=ref({}),loading=ref(false),saving=ref(false),error=ref(''),visible=ref(false),kind=ref('qualification'),formRef=ref(),submitError=ref('')
const form=reactive({id:'home-office-qualification',reason:'',client_id:'',minutes:120})
const usageVisible=ref(false),usageTarget=ref(null),usageFormRef=ref(),usageBody=ref()
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(usageBody)
const usageTitle=computed(()=>`补录今年已居家天数 · ${usageTarget.value?.name||''}`)
const usageForm=reactive({id:'',monthly_hours:Array(12).fill(0),unallocated_days:0,note:''})
const requiredHours=[{required:true,message:'请输入时长，无记录填0',trigger:'change'}]
const usageRules={unallocated_days:requiredHours,...Object.fromEntries(Array.from({length:12},(_,i)=>['monthly_hours.'+i,requiredHours]))}
const totalHours=computed(()=>usageForm.monthly_hours.reduce((sum,h)=>sum+(h||0),(usageForm.unallocated_days||0)*8))
const monthMax=month=>new Date(Date.UTC(data.value.year,month,0)).getUTCDate()*8
const monthlySummary=hours=>hours?.map((h,i)=>h?`${i+1}月 ${h}小时`:'').filter(Boolean).join('、')||''
const rules=computed(()=>({minutes:kind.value==='application'?[{required:true,message:'请选择申请时长'}]:[],reason:kind.value==='qualification'?[{required:true,whitespace:true,message:'请填写申请理由',trigger:'blur'}]:[]}))
const statusLabel=value=>({pending:'待审批',approved:'已批准',rejected:'已驳回'})[value]||value
let controller,sequence=0,alive=true,unsubscribeUsage,unsubscribeRestriction
async function load(){controller?.abort();controller=new AbortController();const id=++sequence;loading.value=true;error.value='';try{const value=props.admin?await getCompanyHomeOffice():await getHomeOffice(requestedDate.value,{signal:controller.signal});if(alive&&id===sequence){data.value=value;emit('eligibility',value)}}catch(e){if(alive&&id===sequence&&e.code!=='ERR_CANCELED')error.value=e.detail||'读取居家办公申请失败'}finally{if(alive&&id===sequence)loading.value=false}}
function open(value){kind.value=value;Object.assign(form,{id:`home-office-${value}`,reason:'',client_id:createRequestId(),minutes:data.value.allowed_minutes?.[0]||120});submitError.value='';visible.value=true}
function close(done){if(saving.value)return;done()}
async function submit(){if(saving.value)return;if(!await formRef.value.validate().catch(()=>false))return;saving.value=true;submitError.value='';try{const payload={client_id:form.client_id,reason:form.reason};const result=kind.value==='qualification'?await applyHomeOfficeQualification(payload):await applyHomeOffice({...payload,requested_date:requestedDate.value,minutes:form.minutes});ElMessage.success(result.message);data.value=result;emit('eligibility',result);visible.value=false}catch(e){submitError.value=typeof e.detail==='string'?e.detail:'申请未提交成功，请重试'}finally{saving.value=false}}
function editUsage(row){clearFieldSearch();usageTarget.value=row;Object.assign(usageForm,{id:`home-usage:${row.user_id}:${data.value.year}`,monthly_hours:[...(row.monthly_hours||Array(12).fill(0))],unallocated_days:row.unallocated_days??row.manual_used_days??0,note:''});submitError.value='';usageVisible.value=true}
function closeUsage(done){if(!saving.value)done()}
async function saveUsage(){if(saving.value||!await usageFormRef.value.validate().catch(()=>false))return;saving.value=true;submitError.value='';try{const result=await saveHomeOfficeUsage({user_id:usageTarget.value.user_id,year:usageTarget.value.year??data.value.year,monthly_hours:usageForm.monthly_hours,unallocated_days:usageForm.unallocated_days,revision:usageTarget.value.revision,note:usageForm.note});ElMessage.success(result.message);usageVisible.value=false;await load()}catch(e){submitError.value=typeof e.detail==='string'?e.detail:'补录未保存成功'}finally{saving.value=false}}
watch(requestedDate,load);onMounted(()=>{load();window.addEventListener('focus',load);unsubscribeUsage=subscribe('home_office_usage_changed',load);unsubscribeRestriction=subscribe('home_office_restriction_changed',load)});onBeforeUnmount(()=>{alive=false;sequence++;controller?.abort();unsubscribeUsage?.();unsubscribeRestriction?.();window.removeEventListener('focus',load)})
</script>
<style scoped>.home-office-panel{font-size:13px;line-height:1.8;min-width:0}.home-office-panel header,.home-office-panel header>div,.home-office-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.home-office-panel header{justify-content:space-between;margin-bottom:12px}.home-office-actions{margin:12px 0}.home-office-panel p{color:#64748b}.home-office-panel h4{margin-bottom:8px}.home-office-panel .el-table{margin-bottom:16px}.usage-history{max-height:560px;overflow-y:auto;overflow-wrap:anywhere}</style>

<style>
.monthly-usage-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}
.monthly-usage-dialog .el-dialog__header,.monthly-usage-dialog .el-dialog__footer{flex:none}
.monthly-usage-dialog .el-dialog__footer{border-top:1px solid var(--el-border-color);padding-top:12px}
.monthly-usage-dialog .el-dialog__body{flex:1;min-height:0;overflow-y:auto}
.monthly-usage-dialog .monthly-hours{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr));gap:0 12px}
.monthly-usage-dialog .el-input-number{width:100%}
.monthly-usage-dialog .usage-total{margin-right:16px;display:inline-block}
</style>
