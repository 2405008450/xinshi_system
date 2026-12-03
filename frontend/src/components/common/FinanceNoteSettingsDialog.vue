<template>
  <FinanceSettingsPanel :embedded="embedded" :model-value="true" title="财务设置 · 说明默认显示" width="min(600px, calc(100vw - 32px))" top="5vh" append-to-body @update:model-value="$emit('close')">
    <p>设置各类项目财务主表和查账追账默认显示的说明。每条项目仍可临时切换内部说明／客户说明。</p>
    <AppForm :model="draft" label-position="top"><el-form-item v-for="(label,module) in financeNoteModules" :key="module" :label="label"><el-select v-model="draft[module]" style="width:100%"><el-option v-for="(caption,key) in financeNoteKinds" :key="key" :value="key" :label="caption" /></el-select></el-form-item></AppForm>
    <p>显示偏好按当前账号保存在本浏览器，切换类型不会修改说明内容。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer><el-button @click="reset">恢复内部说明</el-button><el-button @click="$emit('close')">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
  </FinanceSettingsPanel>
</template>
<script setup>
import FinanceSettingsPanel from './FinanceSettingsPanel.vue'
defineProps({embedded:Boolean})
import {reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {financeNoteModules,financeNoteKinds,readFinanceNoteDefaults,saveFinanceNoteDefaults} from '@/utils/financeNotePreferences'
const emit=defineEmits(['close']),draft=reactive(readFinanceNoteDefaults()),error=ref('')
async function canClose(){if(JSON.stringify(draft)===JSON.stringify(readFinanceNoteDefaults()))return true;try{await ElMessageBox.confirm('说明默认显示有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
defineExpose({canClose})
function reset(){for(const module in financeNoteModules)draft[module]='internal'}
function save(){try{saveFinanceNoteDefaults(draft);ElMessage.success('说明默认显示已保存');emit('close')}catch{error.value='显示偏好保存失败，请检查浏览器存储权限后重试'}}
</script>
