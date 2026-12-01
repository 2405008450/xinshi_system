<template>
  <AppForm ref="form" :model="value" class="report-dinner" aria-label="晚餐时间表单" @submit.prevent>
    <span>是否用晚餐？</span>
    <el-radio-group v-if="editable" :model-value="value.eaten" aria-label="是否用晚餐" @update:model-value="changeChoice"><el-radio :value="true">有</el-radio><el-radio :value="false">无</el-radio></el-radio-group>
    <el-tag v-else>{{modelValue==null?'未记录':value.eaten?'有用晚餐':'未用晚餐'}}</el-tag>
    <span v-if="editable&&modelValue==null" class="dinner-basis">未选择时记为未记录</span>
    <template v-if="value.eaten">
      <el-form-item v-if="editable" label="开始时间" prop="start" :rules="[{required:true,message:'请选择晚餐开始时间',trigger:'change'}]"><el-time-picker :model-value="value.start" format="HH:mm" value-format="HH:mm" placeholder="请选择开始时间" aria-label="晚餐开始时间" @update:model-value="setTime('start',$event)" /></el-form-item>
      <el-form-item v-if="editable" label="结束时间" prop="end" :rules="[{required:true,validator:validateEnd,trigger:'change'}]"><el-time-picker :model-value="value.end" format="HH:mm" value-format="HH:mm" placeholder="请选择结束时间" aria-label="晚餐结束时间" @update:model-value="setTime('end',$event)" /></el-form-item>
      <span v-else>{{value.start}} — {{value.end}}</span>
      <strong v-if="minutes>0">{{minutes}}分钟</strong>
    </template>
    <span class="dinner-basis">按所选报告日期记录；实际用餐仅统计，加班按考勤规则扣除；经确认的管培生免扣20分钟晚餐时间，其他人员不重复扣除。</span>
  </AppForm>
</template>
<script setup>
import {computed,ref} from 'vue'
import AppForm from '@/components/common/AppForm.vue'
const props=defineProps({modelValue:{type:Object,default:null},editable:Boolean})
const emit=defineEmits(['update:modelValue','change'])
const form=ref(null)
const value=computed(()=>props.modelValue||{eaten:null,start:null,end:null})
const minutes=computed(()=>{const toMinute=text=>{const [h,m]=String(text||'').split(':').map(Number);return h*60+m};return toMinute(value.value.end)-toMinute(value.value.start)})
function update(next){emit('update:modelValue',next);emit('change')}
function changeChoice(eaten){update({eaten,start:null,end:null})}
function setTime(key,text){update({...value.value,[key]:text||null})}
function validateEnd(_rule,_value,done){done(!value.value.end?new Error('请选择晚餐结束时间'):!(minutes.value>0)?new Error('晚餐结束时间须晚于开始时间'):undefined)}
defineExpose({validate:()=>props.editable?form.value?.validate():Promise.resolve(true)})
</script>
<style scoped>
.report-dinner{display:flex;align-items:center;justify-content:flex-end;flex-wrap:wrap;gap:10px 16px;padding:10px 0;margin-bottom:8px}.report-dinner :deep(.el-form-item){margin-bottom:0}.report-dinner :deep(.el-date-editor){width:150px}.dinner-basis{font-size:12px;color:#64748b}.report-dinner :deep(.el-form-item.is-error){margin-bottom:18px}@media(max-width:800px){.report-dinner{justify-content:flex-start}}
</style>
