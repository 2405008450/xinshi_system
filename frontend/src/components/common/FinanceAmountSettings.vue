<template>
  <div>
    <p>笔译、口译、标注、招聘均默认显示小数点后两位。调整为0至6位时，统一按所选位数四舍五入；保留原始金额和计算精度。</p>
    <AppForm :model="draft" label-position="top" data-auto-draft="off">
      <el-form-item v-for="(label,module) in financeAmountModules" :key="module" :label="label+'金额小数位数'" :prop="module">
        <el-select v-model="draft[module]" :aria-label="label+'金额小数位数'" style="width:100%">
          <el-option v-for="digits in 7" :key="digits-1" :value="digits-1" :label="`${digits-1}位`" />
        </el-select>
      </el-form-item>
    </AppForm>
    <p>客户管理的对账单也可调整位数，修改后同步该项目类型的财务主表、价格与付款、对账单、发票、特殊结算及查账追账。显示偏好按当前账号保存在本浏览器。</p>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <div class="amount-settings-actions"><el-button @click="reset">恢复默认</el-button><el-button type="primary" @click="save">保存小数位数</el-button></div>
  </div>
</template>
<script setup>
import {reactive,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import AppForm from './AppForm.vue'
import {financeAmountDefaults,financeAmountModules,readFinanceAmountSettings,saveFinanceAmountSettings} from '@/utils/financeAmountDisplay'
const toForm=values=>Object.fromEntries(Object.entries(values).map(([key,value])=>[key,value??'original']))
const draft=reactive(toForm(readFinanceAmountSettings())),error=ref('')
let baseline=JSON.stringify(draft)
function reset(){Object.assign(draft,toForm(financeAmountDefaults))}
function save(){try{saveFinanceAmountSettings(draft);baseline=JSON.stringify(draft);error.value='';ElMessage.success('金额小数位数已保存')}catch{error.value='小数位数保存失败，请检查浏览器存储权限后重试'}}
async function canClose(){if(JSON.stringify(draft)===baseline)return true;try{await ElMessageBox.confirm('金额小数位数有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
defineExpose({canClose})
</script>
<style scoped>.amount-settings-actions{position:sticky;bottom:0;z-index:2;background:var(--el-bg-color,#fff);display:flex;justify-content:flex-end;flex-wrap:wrap;gap:8px;border-top:1px solid var(--el-border-color-light);padding:12px 0 4px}</style>
