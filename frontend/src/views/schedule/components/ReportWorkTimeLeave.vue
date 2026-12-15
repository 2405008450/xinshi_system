<template>
 <AppForm ref="formRef" :model="value" class="report-work-time-leave" label-position="top" aria-label="工作时间请假表单">
  <h4>工作时间请假</h4>
  <el-radio-group v-if="editable" :model-value="value.enabled" aria-label="是否有工作时间请假" @update:model-value="setEnabled"><el-radio :value="true">有</el-radio><el-radio :value="false">无</el-radio></el-radio-group>
  <el-tag v-else>{{value.enabled?'有工作时间请假':'无工作时间请假'}}</el-tag>
  <p class="work-time-leave-note">工作时间内因个人事务需要较长时间离岗，超出合理休息时长（一般至多约1.2—1.5小时）时，请登记工作时间请假，填写实际起止时间及原因。按报告所选日期登记，正式确认后计入月度请假；已登记的请假无需重复填写。</p>
  <div v-for="(entry,index) in value.entries" :key="entry.key" class="work-time-leave-row">
   <template v-if="editable">
    <div class="work-time-leave-times"><el-form-item label="开始时间" :prop="`entries.${index}.start`" :rules="[{required:true,message:'请选择请假开始时间',trigger:'change'}]"><el-time-picker :model-value="entry.start" format="HH:mm" value-format="HH:mm" :aria-label="`第${index+1}段请假开始时间`" @update:model-value="updateEntry(index,'start',$event)" /></el-form-item>
    <el-form-item label="结束时间" :prop="`entries.${index}.end`" :rules="[{validator:(_rule,_value,done)=>validateEnd(index,done),trigger:'change'}]"><el-time-picker :model-value="entry.end" format="HH:mm" value-format="HH:mm" :aria-label="`第${index+1}段请假结束时间`" @update:model-value="updateEntry(index,'end',$event)" /></el-form-item></div>
    <el-form-item label="请假理由" :prop="`entries.${index}.reason`" :rules="[{required:true,whitespace:true,message:'请填写请假理由',trigger:'blur'}]"><el-input :model-value="entry.reason" type="textarea" data-screenshot-editor="own" :rows="2" maxlength="500" :aria-label="`第${index+1}段请假理由`" @update:model-value="updateEntry(index,'reason',$event)" /></el-form-item>
    <el-button link type="danger" @click="remove(index)">删除此时段</el-button>
   </template>
   <p v-else>{{entry.start}}—{{entry.end}} · {{entry.minutes??'-'}}分钟 · {{entry.reason}}</p>
  </div>
  <el-form-item v-if="editable&&value.enabled" prop="entries" :rules="[{validator:(_rule,list,done)=>done(list?.length?undefined:new Error('请至少登记一个请假时段')),trigger:'change'}]"><el-button :disabled="value.entries.length>=20" @click="add">增加请假时段</el-button></el-form-item>
  <p v-if="value.enabled" class="work-time-leave-note">请假分钟按当天有效班次计算，排除午休等非工作时段；保存草稿不计入考勤。</p>
 </AppForm>
</template>
<script setup>
import {computed,ref,nextTick} from 'vue'
import AppForm from '@/components/common/AppForm.vue'
import {createUuid} from '@/utils/uuid'
const props=defineProps({modelValue:Object,editable:Boolean})
const emit=defineEmits(['update:modelValue','change'])
const formRef=ref(),value=computed(()=>props.modelValue||{enabled:false,entries:[]})
const blank=()=>({key:createUuid(),start:null,end:null,reason:''})
function update(next){emit('update:modelValue',next);emit('change')}
function setEnabled(enabled){update({enabled,entries:enabled?(value.value.entries.length?value.value.entries:[blank()]):[]})}
function add(){update({...value.value,entries:[...value.value.entries,blank()]})}
function remove(index){update({...value.value,entries:value.value.entries.filter((_,i)=>i!==index)})}
function updateEntry(index,key,next){update({...value.value,entries:value.value.entries.map((row,i)=>i===index?{...row,[key]:next}:row)});if(key==='start'||key==='end')nextTick(()=>{if(value.value.entries.every(row=>row.start&&row.end))formRef.value?.validateField(value.value.entries.map((_,i)=>`entries.${i}.end`)).catch(()=>{})})}
function validateEnd(index,done){const entry=value.value.entries[index];done(!entry.end?new Error('请选择请假结束时间'):!entry.start||entry.end<=entry.start?new Error('结束时间须晚于开始时间'):value.value.entries.some((row,i)=>i!==index&&row.start&&row.end&&entry.start<row.end&&entry.end>row.start)?new Error('请假时段不能重叠'):undefined)}
async function applyServerError(error){const message=typeof error?.detail==='string'?error.detail:'';if(!value.value.enabled||!value.value.entries.length||!/请假|调休|有效工作时段/.test(message))return false;const found=value.value.entries.findIndex(row=>row.start&&message.includes(row.start));return formRef.value?.applyServerErrors({detail:[{loc:['body','entries',Math.max(found,0),'start'],msg:message,type:'value_error'}]})}
defineExpose({validate:()=>props.editable?formRef.value.validate():Promise.resolve(true),applyServerError})
</script>
<style scoped>
.report-work-time-leave{min-width:0}.report-work-time-leave h4{margin:0 0 8px}.work-time-leave-note{color:#64748b;font-size:12px;line-height:1.6}.work-time-leave-row{border-top:1px solid #e2e8f0;padding-top:10px;margin-top:8px;overflow-wrap:anywhere}.work-time-leave-times{display:flex;gap:10px}.work-time-leave-times>.el-form-item{flex:1;min-width:0}.report-work-time-leave :deep(.el-date-editor){width:100%}
</style>
