<template>
  <div class="order-inherited-extras">
    <el-form-item label="项目子类型" prop="serviceContent" data-dialog-field-search-aliases="服务内容 项目类型">
      <TranslationServiceContentSelect v-model="model.serviceContent" />
      <OrderFieldHint :order="model" field="serviceContent" />
    </el-form-item>
    <el-form-item v-for="item in textFields" :key="item.key" :label="item.label" :prop="item.key">
      <el-input v-model="model[item.key]" type="textarea" :rows="2" :class="{'supplementary-notes':item.key==='remarks'}" placeholder="自动复制上级，可单独编辑" />
      <OrderFieldHint :order="model" :field="item.key" />
    </el-form-item>
  </div>
</template>
<script setup>
import OrderFieldHint from './OrderFieldHint.vue'
import TranslationServiceContentSelect from './TranslationServiceContentSelect.vue'
defineProps({model:{type:Object,required:true}})
const textFields=[{key:'customerRequirementProfessional',label:'客户专业要求'},{key:'customerRequirementSpecial',label:'客户特殊要求'},{key:'remarks',label:'补充说明'}]
</script>
<style scoped>
.order-inherited-extras{width:100%}.supplementary-notes :deep(.el-textarea__inner){color:#2563eb}
</style>
