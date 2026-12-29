<template>
  <DraggableFormDialog :model-value="modelValue" class="finance-settings-dialog" width="min(1180px, calc(100vw - 32px))" top="5vh" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="beforeClose" @update:model-value="emit('update:modelValue',$event)">
    <template #header><DialogFieldSearchHeader ref="fieldSearchRef" v-model="fieldSearchKeyword" title="财务设置" :fetch-suggestions="fetchFieldSuggestions" @select="locateDialogField" @clear="clearFieldSearch" /></template>
    <div ref="body">
      <el-collapse v-model="expanded" @change="rememberPanels">
        <el-collapse-item v-for="item in sections" :key="item.key" :name="item.key" :title="item.title" :data-dialog-field-search-label="item.title" data-dialog-field-search-group :data-dialog-field-search-group-title="item.title">
          <component :is="item.component" v-if="item.component&&visited.includes(item.key)" :ref="instance=>setPanel(item.key,instance)" v-bind="item.props||{}" embedded @close="closePanel(item.key)" />
        </el-collapse-item>
      </el-collapse>
      <el-alert v-if="permissionError" type="warning" :title="permissionError" :closable="false"><el-button link @click="loadPermissions">重新读取权限</el-button></el-alert>
    </div>
    <template #footer><el-button @click="close">关闭</el-button></template>
  </DraggableFormDialog>
</template>
<script setup>
import {computed,defineAsyncComponent,ref,watch} from 'vue'
import DraggableFormDialog from './DraggableFormDialog.vue'
import DialogFieldSearchHeader from './DialogFieldSearchHeader.vue'
import {useDialogFieldSearch} from '@/composables/useDialogFieldSearch'
import {getStatementAccess} from '@/api/statementAccess'
const props=defineProps({modelValue:Boolean}),emit=defineEmits(['update:modelValue'])
const body=ref(),expanded=ref([]),visited=ref([]),canManage=ref(false),permissionError=ref('')
const panels=new Map()
const definitions=[
 {key:'manager-departments',title:'客户部／销售部设置',component:defineAsyncComponent(()=>import('./FinanceManagerDepartmentSettings.vue'))},
 {key:'invoice',title:'发票设置',component:defineAsyncComponent(()=>import('./InvoiceSettingsGroup.vue'))},
 {key:'logo',title:'公司Logo',component:defineAsyncComponent(()=>import('./CustomerStatementSettings.vue')),props:{logoOnly:true}},
 {key:'stamp',title:'公司印章管理',component:defineAsyncComponent(()=>import('./CompanyStampSettings.vue'))},
 {key:'statement',title:'对账单设置'},
 {key:'account',title:'收款账户管理',component:defineAsyncComponent(()=>import('./CollectionAccountDialog.vue'))},
 {key:'notes',title:'说明默认显示',component:defineAsyncComponent(()=>import('./FinanceNoteSettingsDialog.vue'))},
 {key:'decimals',title:'金额设置',component:defineAsyncComponent(()=>import('./FinanceAmountSettings.vue'))},
 {key:'permissions',title:'权限管理',component:defineAsyncComponent(()=>import('@/views/finance/StatementPermissions.vue'))},
]
const sections=computed(()=>definitions.filter(item=>item.key!=='permissions'||canManage.value))
const {fieldSearchRef,fieldSearchKeyword,fetchFieldSuggestions,locateDialogField,clearFieldSearch}=useDialogFieldSearch(body)
function setPanel(key,instance){if(instance)panels.set(key,instance);else panels.delete(key)}
function rememberPanels(keys){visited.value=[...new Set([...visited.value,...keys])]}
function closePanel(key){expanded.value=expanded.value.filter(value=>value!==key);visited.value=visited.value.filter(value=>value!==key)}
let permissionSequence=0
async function loadPermissions(){const seq=++permissionSequence;permissionError.value='';try{const result=await getStatementAccess();if(seq===permissionSequence)canManage.value=Boolean(result.can_manage)}catch{if(seq===permissionSequence)permissionError.value='权限管理入口读取失败，其余设置仍可使用。'}}
async function canClose(){for(const item of sections.value){if(await panels.get(item.key)?.canClose?.()===false)return false}return true}
async function beforeClose(done){if(await canClose())done()}
async function close(){if(await canClose())emit('update:modelValue',false)}
watch(()=>props.modelValue,open=>{if(open){expanded.value=[];visited.value=[];panels.clear();clearFieldSearch();canManage.value=false;void loadPermissions()}else permissionSequence++},{immediate:true})
</script>
<style>
.el-dialog.draggable-form-dialog.finance-settings-dialog{max-width:calc(100vw - 32px)}
.finance-settings-dialog.el-dialog{display:flex;flex-direction:column;max-height:90vh;overflow:hidden}.finance-settings-dialog>.el-dialog__header,.finance-settings-dialog>.el-dialog__footer{flex:none}.finance-settings-dialog>.el-dialog__body{flex:1;min-height:0;overflow-y:auto}.finance-settings-dialog>.el-dialog__footer{border-top:1px solid var(--el-border-color-light);background:var(--el-fill-color-light)}.finance-settings-dialog .el-collapse-item__header{font-size:16px;font-weight:600;min-height:60px}.finance-settings-dialog .el-collapse-item.is-active>.el-collapse-item__wrap{overflow:visible}.finance-settings-dialog .el-collapse-item__content{padding:8px 16px 20px}.finance-settings-dialog .el-collapse-item{scroll-margin-top:12px}@media(max-width:600px){.finance-settings-dialog .el-collapse-item__content{padding-inline:0}}
</style>
