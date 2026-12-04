<template>
  <el-popover v-model:visible="visible" trigger="click" placement="bottom-end" :width="'min(640px, calc(100vw - 32px))'">
    <template #reference><el-button>显示设置</el-button></template>
    <div class="statement-display-settings" data-auto-draft="off">
      <div class="display-heading"><strong>显示设置</strong><el-button link @click="visible=false">关闭</el-button></div>
      <div class="display-content">
        <AppForm :model="modelValue" label-position="top" data-auto-draft="off">
          <div class="display-grid">
            <el-form-item label="客户名称显示"><el-select :model-value="modelValue.clientNameMode||'full'" aria-label="客户名称显示" @update:model-value="update('clientNameMode',$event)"><el-option label="全称" value="full"/><el-option label="简称" value="short"/><el-option label="不显示" value="hidden"/></el-select></el-form-item>
            <el-form-item label="子客户显示"><el-select :model-value="modelValue.subClientDisplay||'header'" aria-label="子客户显示" @update:model-value="update('subClientDisplay',$event)"><el-option label="不显示" value="hidden"/><el-option label="在左上角显示" value="header"/><el-option label="在对账单中显示" value="column"/></el-select></el-form-item>
            <el-form-item v-for="(label,kind) in financeAmountKinds" :key="kind" :label="label+'小数位数'"><el-select :model-value="modelValue.amountDigits?.[kind]??financeAmountDigits(module,kind)" :aria-label="label+'小数位数'" @change="update('amountDigits',{...modelValue.amountDigits,[kind]:$event})"><el-option v-for="value in 7" :key="value-1" :value="value-1" :label="`${value-1}位`"/></el-select></el-form-item>
          </div>
          <el-form-item label="显示信息"><div class="column-options"><el-checkbox v-for="(label,key) in metadataLabels" :key="key" :model-value="!(modelValue.hiddenColumns||[]).includes(key)" @change="toggle(key,$event)">{{label}}</el-checkbox></div></el-form-item>
          <el-form-item label="显示栏目"><div class="column-options"><el-checkbox v-for="(label,key) in labels" :key="key" :model-value="!(modelValue.hiddenColumns||[]).includes(key)" @change="toggle(key,$event)">{{label}}</el-checkbox></div></el-form-item>
        </AppForm>
        <p>仅适用于当前客户。勾选即显示；调整立即同步本客户的预览、PDF、Excel及打印。隐藏栏目不改变原始数据及合计金额。</p>
        <el-button link @click="update('hiddenColumns',[])">显示全部栏目</el-button>
      </div>
    </div>
  </el-popover>
</template>
<script setup>
import {computed,ref} from 'vue'
import AppForm from './AppForm.vue'
import {financeAmountKinds,financeAmountDigits} from '@/utils/financeAmountDisplay'
const props=defineProps({modelValue:{type:Object,required:true},module:{type:String,default:'translation'}})
const emit=defineEmits(['update:modelValue'])
const visible=ref(false)
const metadataLabels={statement_number:'对账单编号',billing_month:'账单月份',tax_label:'含税／不含税',issue_date:'账单日期',account_information:'收款账户信息'}
const labels=computed(()=>({sequence:'序号',received_date:props.module==='interpretation'?'订单日期':'来稿日期',project_name:'项目名称',language_pair:({interpretation:'口译方向',annotation:'收费类型',recruitment:'职位／服务费类型'}[props.module]||'翻译方向'),workload:'工作量',unit_price:'单价',subtotal:'小计',remarks:'备注'}))
function update(key,value){emit('update:modelValue',{...props.modelValue,[key]:value})}
function toggle(key,show){const hidden=new Set(props.modelValue.hiddenColumns||[]);show?hidden.delete(key):hidden.add(key);update('hiddenColumns',[...hidden])}
</script>
<style scoped>.display-heading{display:flex;align-items:center;justify-content:space-between}.display-content{max-height:min(560px,calc(100vh - 180px));overflow:auto}.display-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 14px}.display-grid :deep(.el-select){width:100%}.column-options{display:flex;gap:0 12px;flex-wrap:wrap}.column-options .el-checkbox{margin:0}p{font-size:12px;color:var(--el-text-color-secondary)}@media(max-width:480px){.display-grid{grid-template-columns:1fr}}</style>
