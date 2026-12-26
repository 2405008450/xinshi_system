<template>
  <el-popover title="补充 @" placement="top-end" trigger="click" :width="360" data-auto-draft="off" @show="load">
    <template #reference><el-button :disabled="disabled" :loading="loading">会话补充 @{{ modelValue.length ? `（${modelValue.length}）` : '' }}</el-button></template>
    <p>补充本次发送会话的提醒对象，适用于发送会话及会话和邮件，不影响邮件收件人。点选即生效，可直接关闭小窗或保存项目。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-button v-if="error" link type="primary" @click="load">重新加载</el-button>
    <AudienceSelect data-auto-draft="off" :teleported="false" :model-value="modelValue" @update:model-value="updateAudience" :loading="loading" :disabled="disabled || loading || !!error" multiple filterable clearable placeholder="可补充 @全体、部门或人员" style="width:100%">
      <el-option v-for="item in audience" :key="item.value" :value="item.value" :label="item.label" />
    </AudienceSelect>
  </el-popover>
</template>
<script setup>
import {onBeforeUnmount,ref} from 'vue'
// 此处是本次发送的即时提醒对象，不使用全局多选临时确认控件。
import {ElSelect as AudienceSelect} from 'element-plus'
import 'element-plus/es/components/select/style/css'
import api from '@/api/index'
import {getLocalizedErrorMessage} from '@/utils/errorMessages'
const props=defineProps({modelValue:{type:Array,default:()=>[]},disabled:Boolean,audienceEndpoint:{type:String,default:'/project-delivery/audience'}})
const emit=defineEmits(['update:modelValue'])
function updateAudience(values){if(!props.disabled)emit('update:modelValue',[...values])}
const loading=ref(false),error=ref(''),audience=ref([])
let sequence=0,controller
onBeforeUnmount(()=>{sequence++;controller?.abort()})
async function load(){
 if(loading.value)return
 const current=++sequence;controller?.abort();controller=new AbortController()
 loading.value=true;error.value=''
 try{const result=await api.get(props.audienceEndpoint,{signal:controller.signal});if(current===sequence)audience.value=result.audience||[]}
 catch(reason){if(current===sequence)error.value='会话补充 @ 名单加载失败：'+getLocalizedErrorMessage(reason,'请重试')}
 finally{if(current===sequence)loading.value=false}
}
</script>
