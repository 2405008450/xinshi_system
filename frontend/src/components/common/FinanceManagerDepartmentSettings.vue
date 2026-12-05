<template>
  <div class="finance-manager-department-settings">
    <p>分别设置各窗口客户经理筛选中的人员范围，默认“客户部和销售部”。兼任成员也会列入。没有独立客户经理筛选的窗口沿用来源窗口已选的客户经理。</p>
    <AppForm :model="draft" label-position="top" data-auto-draft="off">
      <section v-for="group in groups" :key="group"><h4>{{group}}</h4><div class="department-settings-grid">
        <el-form-item v-for="item in financeManagerWindows.filter(row=>row.group===group)" :key="item.key" :label="group+' · '+item.label" :prop="item.key">
          <el-select v-model="draft[item.key]" :aria-label="group+' · '+item.label+'人员范围'"><el-option v-for="(label,value) in financeManagerDepartmentLabels" :key="value" :label="label" :value="value"/></el-select>
        </el-form-item>
      </div></section>
    </AppForm>
    <p>按当前账号保存在本浏览器，刷新后继续生效；不同窗口及项目类型分别设置。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false"/>
    <div class="department-settings-actions"><el-button @click="reset">恢复默认</el-button><el-button type="primary" @click="save">保存人员范围</el-button></div>
  </div>
</template>
<script setup>
import {reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import AppForm from './AppForm.vue'
import {financeManagerWindows,financeManagerDepartmentLabels,readFinanceManagerDepartments,saveFinanceManagerDepartments,normalizeFinanceManagerDepartments} from '@/utils/financeManagerDepartments'
const groups=[...new Set(financeManagerWindows.map(row=>row.group))]
const draft=reactive(readFinanceManagerDepartments()),error=ref('')
let baseline=JSON.stringify(draft)
function reset(){Object.assign(draft,normalizeFinanceManagerDepartments({}))}
function save(){try{saveFinanceManagerDepartments(draft);baseline=JSON.stringify(draft);error.value='';ElMessage.success('客户部／销售部人员范围已保存')}catch{error.value='人员范围保存失败，请检查浏览器存储权限后重试'}}
async function canClose(){if(JSON.stringify(draft)===baseline)return true;try{await ElMessageBox.confirm('人员范围有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
defineExpose({canClose})
</script>
<style scoped>
.department-settings-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 20px}.department-settings-actions{position:sticky;bottom:0;z-index:2;background:var(--el-bg-color,#fff);display:flex;justify-content:flex-end;gap:8px;padding:12px 0;border-top:1px solid var(--el-border-color-light)}@media(max-width:600px){.department-settings-grid{grid-template-columns:minmax(0,1fr)}}
</style>
