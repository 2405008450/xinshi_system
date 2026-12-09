<template>
  <div class="research-model-cards">
    <section v-for="(item, index) in items" :key="offset + index" class="research-model-card" :data-dialog-field-search-group="`model-${offset + index}`" :data-dialog-field-search-group-title="`${label}${offset + index + 1}`">
      <header><strong>{{ label }} {{ offset + index + 1 }}</strong><el-button link type="danger" @click="$emit('remove', offset + index)">移除</el-button></header>
      <el-form-item :label="label + '厂商'" :prop="`research.models.${offset + index}.vendor`"><el-input v-model="item.vendor" maxlength="300" /></el-form-item>
      <el-form-item :label="label + '名称'" :prop="`research.models.${offset + index}.subject_name`"><el-input v-model="item.subject_name" maxlength="300" /></el-form-item>
      <el-form-item v-if="label === '模型'" label="模型参数" :prop="`research.models.${offset + index}.parameters`"><el-input v-model="item.parameters" type="textarea" :rows="3" maxlength="10000" /></el-form-item>
      <el-form-item :label="label + '简要说明'" :prop="`research.models.${offset + index}.description`"><el-input v-model="item.description" type="textarea" :rows="4" maxlength="30000" /></el-form-item>
    </section>
  </div>
</template>
<script setup>
defineProps({items:{type:Array,required:true},offset:{type:Number,default:0},label:{type:String,default:'模型'}})
defineEmits(['remove'])
</script>
<style scoped>
.research-model-cards{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;align-items:start}
.research-model-card{min-width:0;border:1px solid var(--el-border-color);border-radius:8px;padding:12px}
.research-model-card header{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px}
@media(max-width:1100px){.research-model-cards{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:680px){.research-model-cards{grid-template-columns:minmax(0,1fr)}}
</style>
