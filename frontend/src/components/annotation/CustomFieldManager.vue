<template>
  <el-popover title="动态字段管理" v-model:visible="visible" trigger="click" placement="bottom-end" :width="520">
    <template #reference><el-button :disabled="disabled">{{ buttonLabel }}</el-button></template>
    <div class="manager" v-loading="loading">
      <div class="manager__header"><strong>动态字段管理</strong><el-button type="primary" link @click="startAdd">新增字段</el-button></div>
      <CollapsibleHint v-if="scopeHint"><el-alert  class="manager__hint" :title="scopeHint" type="info" :closable="false" show-icon /></CollapsibleHint>
      <el-table :data="fields" size="small" max-height="320">
        <el-table-column prop="fieldLabel" label="字段名" min-width="120" />
        <el-table-column prop="dataType" label="类型" width="105" />
        <el-table-column label="状态" width="70"><template #default="{row}"><el-tag :type="row.isActive?'success':'info'" size="small">{{ row.isActive?'启用':'停用' }}</el-tag></template></el-table-column>
        <el-table-column label="操作" width="130"><template #default="{row}"><el-button link type="primary" @click="startEdit(row)">编辑</el-button><el-button v-if="row.isActive" link type="danger" @click="disable(row)">停用</el-button><el-button v-else link type="success" @click="restore(row)">恢复</el-button></template></el-table-column>
      </el-table>
    </div>
  </el-popover>
  <DraggableFormDialog v-model="dialogVisible" @closed="formRef?.clearValidate()" :title="editingId?'编辑动态字段':'新增动态字段'" width="min(620px, calc(100vw - 32px))" append-to-body>
    <AppForm ref="formRef" :model="form" :rules="rules" label-width="90px"><el-form-item v-if="!autoFieldKey" label="字段键" prop="fieldKey"><el-input v-model="form.fieldKey" :disabled="!!editingId" placeholder="例如 delivery_batch" /></el-form-item><el-form-item label="显示名称" prop="fieldLabel"><el-input v-model="form.fieldLabel" placeholder="例如：验收批次" /></el-form-item><el-form-item label="数据类型" prop="dataType"><el-select v-model="form.dataType" style="width:100%"><el-option v-for="item in types" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item><el-form-item v-if="form.dataType.includes('select')" label="选项" prop="options"><el-select v-model="form.options" multiple filterable allow-create default-first-option style="width:100%" /></el-form-item><el-form-item label="设置"><el-checkbox v-model="form.isRequired">必填</el-checkbox><el-checkbox v-model="form.isActive">启用</el-checkbox></el-form-item></AppForm>
    <template #footer><el-button @click="dialogVisible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存</el-button></template>
  </DraggableFormDialog>
</template>

<script setup>
import CollapsibleHint from '@/components/common/CollapsibleHint.vue'

import { refreshAfterSave } from '@/utils/postSaveRefresh.js'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createCustomField, deleteCustomField, getCustomFields, updateCustomField } from '@/api/annotationOps'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { getLocalizedErrorMessage } from '@/utils/errorMessages'

const props = defineProps({ tableCode:{type:String,required:true}, projectId:{type:String,default:''}, buttonLabel:{type:String,default:'动态字段'}, disabled:{type:Boolean,default:false}, scopeHint:{type:String,default:''}, autoFieldKey:{type:Boolean,default:false} })
const emit = defineEmits(['changed'])
const visible=ref(false),dialogVisible=ref(false),loading=ref(false),saving=ref(false),editingId=ref(''),fields=ref([])
const types=computed(()=>[
  ['text','文本'],['number','数字'],['date','日期'],['datetime','日期时间'],['boolean','是/否'],
  ['single_select','单选'],['multi_select','多选'],['url','链接'],
  ...(props.tableCode==='account_assignment'?[['image','图片']]:[]),
].map(([value,label])=>({value,label})))
const empty=()=>({projectId:props.projectId||null,tableCode:props.tableCode,fieldKey:'',fieldLabel:'',dataType:'text',options:[],isRequired:false,isActive:true})
const form=reactive(empty()),formRef=ref(null)
const rules=computed(()=>({
  fieldKey:[{required:true,pattern:/^[a-z][a-z0-9_]*$/,max:100,message:'字段键需以小写字母开头，仅含小写字母、数字和下划线，最多100字',trigger:'blur'}],
  fieldLabel:[{required:true,whitespace:true,max:150,message:'请填写显示名称（最多150字）',trigger:'blur'}],
  dataType:[{required:true,message:'请选择数据类型',trigger:'change'}],
  options:form.dataType.includes('select')?[{type:'array',required:true,min:1,message:'请至少配置一个选项',trigger:'change'}]:[],
}))
const load=async()=>{loading.value=true;try{fields.value=await getCustomFields(props.tableCode,props.projectId||null,true)}finally{loading.value=false}}
const generateFieldKey=()=>`custom_${Date.now().toString(36)}_${Math.random().toString(36).slice(2,7)}`
const startAdd=()=>{editingId.value='';Object.assign(form,empty(),{fieldKey:props.autoFieldKey?generateFieldKey():''});dialogVisible.value=true}
const startEdit=(row)=>{editingId.value=row.id;Object.assign(form,empty(),row);dialogVisible.value=true}
const payload=source=>({projectId:source.projectId||null,tableCode:source.tableCode,fieldKey:source.fieldKey,fieldLabel:source.fieldLabel.trim(),dataType:source.dataType,options:source.options||[],sequenceNo:source.sequenceNo||null,isRequired:Boolean(source.isRequired),isActive:Boolean(source.isActive)})
const save=async()=>{if(saving.value)return;if(!await formRef.value?.validate().catch(()=>false))return;if(saving.value)return;saving.value=true;try{const data=payload(form);const action=editingId.value?updateCustomField(editingId.value,data):createCustomField(data);await action;ElMessage.success('动态字段已保存');dialogVisible.value=false;emit('changed');await refreshAfterSave(load)}catch(error){await formRef.value?.applyServerErrors(error);ElMessage.error(error.detail||'保存失败')}finally{saving.value=false}}
const disable=async(row)=>{
  visible.value=false
  try{
    await ElMessageBox.confirm(`停用“${row.fieldLabel}”？该列会从当前项目表隐藏，但历史值会保留。`,'受限删除',{type:'warning',confirmButtonText:'确认停用',cancelButtonText:'取消'})
    await deleteCustomField(row.id)
    await load()
    emit('changed')
    ElMessage.success('字段已停用，历史值已保留')
  }catch(error){
    if(error==='cancel'||error==='close') return
    ElMessage.error(getLocalizedErrorMessage(error,'停用失败'))
  }
}
const restore=async(row)=>{saving.value=true;try{await updateCustomField(row.id,payload({...row,isActive:true}));await load();emit('changed');ElMessage.success('字段已恢复')}catch(error){ElMessage.error(error.detail||'恢复失败')}finally{saving.value=false}}
onMounted(load)
watch(()=>[props.tableCode,props.projectId],()=>load())
</script>

<style scoped>.manager__header{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}.manager__hint{margin-bottom:10px}</style>
