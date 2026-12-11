<template>
  <details :key="resetKey" class="finance-settings-disclosure" :open="defaultOpen" data-dialog-field-search-group :data-dialog-field-search-group-title="title">
    <summary><strong data-dialog-field-search-group-title>{{title}}</strong></summary>
    <div class="finance-settings-disclosure-content"><slot /></div>
  </details>
</template>
<script setup>
defineProps({title:{type:String,required:true},resetKey:{type:[String,Number,Boolean],default:''},defaultOpen:Boolean})
</script>
<style scoped>
.finance-settings-disclosure{min-width:0}
.finance-settings-disclosure>summary{cursor:pointer;font-size:14px;line-height:1.6;user-select:none}
.finance-settings-disclosure>summary:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:3px}
.finance-settings-disclosure-content{margin-top:12px;min-width:0}
</style>
