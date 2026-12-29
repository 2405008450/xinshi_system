<template>
  <el-popover v-if="missing.length" trigger="click" placement="left" :width="760" :title="`未填写${label}的子订单`">
    <template #reference><el-button link type="warning" :class="{'mark-missing':compact}" :title="missing.length+' 个子订单未填写'+label" :aria-label="`查看${row.order_no}未填写${label}的子订单`">{{compact?'×':missing.length+' 个子订单未填写'}}</el-button></template>
    <div class="missing-process-orders"><el-table :data="missing" border size="small"><el-table-column prop="order_no" label="子订单号" min-width="170"/><el-table-column prop="project_name" label="项目名称" min-width="230"/><el-table-column label="操作" width="140"><template #default="{row:child}"><FinanceProcessWorkloadEditor v-if="module==='translation'&&field==='workload'" :row="child"/><el-button v-else link type="primary" @click="emit('price',child)">填写{{label}}</el-button></template></el-table-column></el-table></div>
  </el-popover>
  <span v-else :title="label+' · '+display" :class="compact?(isFilled?'mark-filled':'mark-missing'):''">
    <FinanceProcessWorkloadEditor v-if="module==='translation'&&field==='workload'&&!row.children?.length" :row="row" :label="text"/>
    <el-button v-else link :type="isFilled?'primary':'warning'" @click="emit('price',row)">{{text}}</el-button>
  </span>
</template>
<script setup>
import {computed} from 'vue'
import FinanceProcessWorkloadEditor from './FinanceProcessWorkloadEditor.vue'
const props=defineProps({row:{type:Object,required:true},field:{type:String,required:true},module:{type:String,default:'translation'},compact:Boolean})
const text=computed(()=>props.compact?(isFilled.value?'✓':'×'):display.value)
const emit=defineEmits(['price'])
const label=computed(()=>({workload:props.module==='recruitment'?'人数':'工作量',price:'单价',direction:'翻译方向',quotation:'报价单需求',statementRequirement:'对账单需求',tax:'含税设置'})[props.field])
const missing=computed(()=>props.row.missingChildren?.[props.field]||[])
const isFilled=computed(()=>props.field==='direction'?props.row.directionFilled:['quotation','statementRequirement','tax'].includes(props.field)?props.row.requirements?.[props.field]:props.row.completion?.[props.field])
const display=computed(()=>!isFilled.value?'未填写':props.field==='quotation'?(props.row.quotation_required?'需报价单':'无需报价单'):props.field==='statementRequirement'?(props.row.statement_requirement?'需对账单':'无需对账单'):props.field==='tax'?({incl_tax:'含税',excl_tax:'不含税'}[props.row.tax_mode]||'已填写'):'已填写')
</script>
<style scoped>
.mark-filled :deep(.el-button),.mark-missing :deep(.el-button),.el-button.mark-missing{font-weight:bold;font-size:17px;color:#b91c1c}
.mark-filled :deep(.el-button){color:#047857}
</style>
<style scoped>.missing-process-orders{max-height:560px;overflow:auto}.missing-process-orders :deep(.cell){overflow-wrap:anywhere;white-space:normal}</style>
