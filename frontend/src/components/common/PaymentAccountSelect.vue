<template>
  <div class="payment-account-select">
    <el-select :model-value="modelValue" filterable clearable :loading="loading && !items.length" :placeholder="placeholder" style="width:100%" @visible-change="refreshOnOpen" @update:model-value="select">
      <el-option v-for="row in items" :key="row.id" :label="row.name" :value="row.name"/>
      <el-option v-if="modelValue&&!items.some(row=>row.name===modelValue)" :label="modelValue+'（历史值）'" :value="modelValue" disabled/>
      <el-option v-if="canAdd" label="自定义添加" value="__add_payment_account__"/>
    </el-select>
    <small v-if="error" class="account-error">{{error}} <el-button link type="primary" @click="load(true)">重试</el-button></small>
  </div>
</template>
<script setup>
import {ElMessageBox,ElMessage} from 'element-plus'
import {useBusinessOptions} from '@/composables/useBusinessOptions'
import {computed} from 'vue'
const props=defineProps({placeholder:{type:String,default:'请选择收款账户'},extra:String,modelValue:{type:String,default:''}})
const emit=defineEmits(['update:modelValue'])
const {items:accounts,loading,error,canAdd,load,add}=useBusinessOptions('payment_account')
const items=computed(()=>props.extra&&!accounts.value.some(row=>row.name===props.extra)
 ? [{id:'operator',name:props.extra},...accounts.value] : accounts.value)
defineExpose({names:computed(()=>items.value.map(row=>row.name)),loading})
function refreshOnOpen(visible){
 // 首次加载由挂载触发。展开时保留已加载账户，避免重复取消正在进行的请求。
 if(visible && !loading.value) void load(true)
}
async function select(value){
 if(value!=='__add_payment_account__'){if(!value||items.value.some(row=>row.name===value))emit('update:modelValue',value||'');return}
 let result;try{result=await ElMessageBox.prompt('新增后保存到数据库，四类项目与其他设备共用。名称最多50字。','自定义添加收款账户',{confirmButtonText:'保存并选用',cancelButtonText:'取消',inputValidator:value=>!!value?.trim()&&value.trim().length<=50&&!/[\x00-\x1f]/.test(value)&&value.trim()!=='__add_payment_account__'||'请输入1～50字的有效账户名称'})}catch{return}
 try{const row=await add(result.value.trim());emit('update:modelValue',row.name);ElMessage.success('收款账户已保存到共用名单')}catch(e){error.value=e.detail||e.message||'新增失败，原选择保留'}
}
</script>
<style scoped>.payment-account-select{width:100%;min-width:0}.account-error{color:var(--el-color-danger);white-space:normal;line-height:1.5}</style>
