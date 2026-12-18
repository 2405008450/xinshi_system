<template>
  <div>
    <p>四类项目分别设置单价、小计和总价等金额的小数位数，默认 4、2、2 位。各项可独立调整为 0 至 6 位，显示时四舍五入，保留原始金额和计算精度。</p>
    <AppForm :model="draft" label-position="top" data-auto-draft="off">
      <section v-for="(label,module) in financeAmountModules" :key="module"><h4>{{label}}</h4><div class="precision-grid"><el-form-item v-for="(kindLabel,kind) in financeAmountKinds" :key="kind" :label="kindLabel+'小数位数'" :prop="module+'.'+kind">
        <el-select v-model="draft[module][kind]" :aria-label="label+kindLabel+'小数位数'" style="width:100%">
          <el-option v-for="digits in 7" :key="digits-1" :value="digits-1" :label="`${digits-1}位`" />
        </el-select>
      </el-form-item></div></section>
    </AppForm>
    <p>如需单独指定某个客户的位数，请打开「客户管理 → 编辑 → 财务信息 → 客户财务设置 → 小数位数设置」。客户单独指定的位数优先，其他项跟随这里的设置。跨项目类型汇总时，未指定的项取所含类型中该项最多的小数位数。显示偏好按当前账号保存在本浏览器。</p>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <div class="amount-settings-actions"><el-button @click="reset">恢复默认</el-button><el-button type="primary" @click="save">保存小数位数</el-button></div>
  </div>
</template>
<script setup>
import {reactive,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import AppForm from './AppForm.vue'
import {financeAmountDefaults,financeAmountModules,financeAmountKinds,financeAmountDigits,readFinanceAmountSettings,saveFinanceAmountSettings} from '@/utils/financeAmountDisplay'
const toForm=values=>Object.fromEntries(Object.entries(values).map(([key,value])=>[key,{...value}]))
const draft=reactive(toForm(readFinanceAmountSettings())),error=ref('')
let baseline=JSON.stringify(draft)
watch(()=>Object.keys(financeAmountModules).flatMap(module=>Object.keys(financeAmountKinds).map(kind=>financeAmountDigits(module,kind))),()=>{if(JSON.stringify(draft)===baseline){Object.assign(draft,toForm(readFinanceAmountSettings()));baseline=JSON.stringify(draft)}})
function reset(){Object.assign(draft,toForm(financeAmountDefaults))}
function save(){try{saveFinanceAmountSettings(draft);baseline=JSON.stringify(draft);error.value='';ElMessage.success('金额小数位数已保存')}catch{error.value='小数位数保存失败，请检查浏览器存储权限后重试'}}
async function canClose(){if(JSON.stringify(draft)===baseline)return true;try{await ElMessageBox.confirm('金额小数位数有未保存的修改，是否放弃？','关闭财务设置',{confirmButtonText:'放弃修改',cancelButtonText:'继续编辑'});return true}catch{return false}}
defineExpose({canClose})
</script>
<style scoped>.amount-settings-actions{position:sticky;bottom:0;z-index:2;background:var(--el-bg-color,#fff);display:flex;justify-content:flex-end;flex-wrap:wrap;gap:8px;border-top:1px solid var(--el-border-color-light);padding:12px 0 4px}</style>

<style scoped>.precision-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}@media(max-width:600px){.precision-grid{grid-template-columns:minmax(0,1fr)}}</style>
