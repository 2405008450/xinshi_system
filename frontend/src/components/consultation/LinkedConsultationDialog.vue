<template>
  <DraggableFormDialog :model-value="true" title="关联咨询详情" width="min(960px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close class="linked-consultation-dialog" @update:model-value="value=>{if(!value)emit('close')}">
    <template #header><span class="linked-consultation-title" @mousedown.stop>关联咨询详情 · {{detail?.consultation_code||consultationCode||'-'}}</span></template>
    <div v-loading="loading" class="linked-consultation-content" aria-live="polite">
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon><el-button link @click="load">重试</el-button></el-alert>
      <el-descriptions v-else-if="detail" :column="2" border size="small">
        <el-descriptions-item v-for="field in fields" :key="field.label" :label="field.label" :span="field.wide?2:1"><span class="linked-consultation-value">{{field.value??'-'}}</span></el-descriptions-item>
      </el-descriptions>
      <el-empty v-else-if="!loading" description="未找到关联咨询" />
    </div>
    <template #footer><el-button @click="emit('close')">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed,onMounted,onBeforeUnmount,ref} from 'vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import {getConsultation} from '@/api/consultations'
import {getUsers} from '@/api/users'
import {formatDateTimeMinute} from '@/utils/dateTime'
const props=defineProps({consultationId:{type:String,required:true},consultationCode:{type:String,default:''}})
const emit=defineEmits(['close'])
const detail=ref(null),users=ref([]),loading=ref(false),error=ref('')
let sequence=0
const statusLabels={following:'跟进中',emphasis:'重点跟进',failed:'未成交',success:'已确认'}
const methodLabels={wechat:'微信',phone:'电话',email:'邮件',online:'在线咨询',onsite:'上门',other:'其他'}
const typeLabels={simple:'简单咨询',translation:'笔译项目',interpretation:'口译项目',annotation:'标注项目',recruitment:'招聘项目', development:'开发/AI项目',dubbing:'配音项目',subtitle:'（音视频）转录/字幕项目',notarization:'公证项目',certification:'认证项目',equipment_rental:'其他项目',other:'其他项目'}
const person=id=>{const user=users.value.find(item=>item.id===id);return user?.full_name||user?.username||'-'}
const fields=computed(()=>{
  const row=detail.value||{},intake=row.project_intake||{}
  const date=value=>value?formatDateTimeMinute(value):'-'
  const method=methodLabels[row.consultation_method]||row.consultation_method||'-'
  return [
    ['咨询编号',row.consultation_code],['客户编号',row.client_code],['客户全称',row.client_name],['客户简称',row.client_short_name],['子客户',row.sub_client_short_name||row.sub_client_name],
    ['咨询时间',date(row.consultation_time)],['咨询状态',statusLabels[row.status]||row.status],['咨询方式',row.consultation_method_detail?`${method}（${row.consultation_method_detail}）`:method],
    ['客户来源',row.client_source],['来源关键词',row.source_keyword],['咨询类型',typeLabels[row.consultation_type]||row.consultation_type],['项目名称',row.project_name],
    ['关联项目', [row.linked_project_order_no,row.linked_project_name].filter(Boolean).join(' · '),true],
    ['子客户/联系人',row.contact_name],['客户单号/标识',row.customer_order_no],['客户经理',person(row.customer_service_id)],['销售人员',person(row.sales_person_id)],['跟进人',person(row.follow_up_person_id)],
    ['处理方式',row.handling_method],['跟进次数',row.follow_up_count??0],['跟进时间',date(row.follow_up_time)],['跟进状态',row.follow_up_status,true],
    ['咨询描述',row.consultation_description,true],['跟进备注',row.follow_up_remarks,true],['备注',row.remarks,true],
    ...Object.entries({service_content:'项目子类型',file_type_secondary:'文本类型',project_contract_type:'合同类型',language_pair:'翻译方向',original_storage_path:'原文路径',customer_requirement_professional:'客户专业要求',customer_requirement_special:'客户特殊要求'}).filter(([key])=>intake[key]).map(([key,label])=>[label,intake[key],true]),
    ['创建时间',date(row.created_at)],['更新时间',date(row.updated_at)],
  ].map(([label,value,wide])=>({label,value:value===''?'-':value,wide}))
})
async function load(){
  const current=++sequence;loading.value=true;error.value='';detail.value=null
  try{
    const [record,people]=await Promise.all([getConsultation(props.consultationId),getUsers().catch(()=>[])])
    if(current!==sequence)return
    detail.value=record;users.value=Array.isArray(people)?people:people?.items||[]
  }catch(reason){if(current===sequence)error.value=reason?.detail||reason?.message||'关联咨询加载失败，请重试'}
  finally{if(current===sequence)loading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>{sequence++})
</script>
<style scoped>
.linked-consultation-title{user-select:text;cursor:text;font-size:18px;font-weight:600;overflow-wrap:anywhere}.linked-consultation-content{min-height:120px}.linked-consultation-value{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word}
</style>
