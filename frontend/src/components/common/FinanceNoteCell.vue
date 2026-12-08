<template>
  <div class="finance-note-cell">
    <el-select v-model="selected" size="small" :aria-label="`${row.order_no||row.orderNo||row.project_name||row.projectName||'项目'} 说明类型`" style="width:130px">
      <el-option v-for="(label,key) in financeNoteKinds" :key="key" :value="key" :label="label" />
    </el-select>
    <InlineTextField :model-value="financeNoteValue(row,selected)" :label="financeNoteKinds[selected]" :editable="editable" :disabled="disabled" multiline collapse-screenshot-hint :maxlength="5000" :empty-as-null="false" :save-field="value=>saveField(selected,value)" @saved="$emit('saved',$event)" @conflict="$emit('conflict',$event)" />
  </div>
</template>
<script setup>
import {defineAsyncComponent} from 'vue'
const InlineTextField=defineAsyncComponent(()=>import('./InlineTextField.vue'))
import {financeNoteKinds,financeNoteValue,useFinanceNoteSelection} from '@/utils/financeNotePreferences'
const props=defineProps({row:{type:Object,required:true},module:{type:String,required:true},editable:Boolean,disabled:Boolean,saveField:Function})
defineEmits(['saved','conflict'])
const selected=useFinanceNoteSelection(()=>props.module,()=>props.row.id||props.row.orderNo||props.row.order_no)
</script>
<style scoped>.finance-note-cell{display:grid;gap:6px;min-width:0;white-space:pre-wrap;overflow-wrap:anywhere}.finance-note-cell :deep(.inline-text-field__value){white-space:pre-wrap}</style>
