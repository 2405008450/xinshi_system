<template>
  <el-collapse v-model="expanded">
    <el-collapse-item name="public" title="公司公章" data-dialog-field-search-label="公司公章" data-dialog-field-search-group data-dialog-field-search-group-title="公司公章">
      <el-collapse v-model="openCompanies" @change="remember">
        <el-collapse-item v-for="(company,key) in financeSubjectCompanies" :key="key" :name="key" :title="company" :data-dialog-field-search-label="company" data-dialog-field-search-group :data-dialog-field-search-group-title="company">
          <CustomerStatementSettings v-if="visited.includes(key)" :ref="instance=>setPanel(key,instance)" embedded :fixed-subject="key" @close="closePanel(key)" />
        </el-collapse-item>
      </el-collapse>
    </el-collapse-item>
  </el-collapse>
</template>
<script setup>
import {ref} from 'vue'
import CustomerStatementSettings from './CustomerStatementSettings.vue'
import {financeSubjectCompanies} from '@/utils/financeSubjects'
const expanded=ref([]),openCompanies=ref([]),visited=ref([]),panels=new Map()
function remember(keys){visited.value=[...new Set([...visited.value,...keys])]}
function setPanel(key,instance){if(instance)panels.set(key,instance);else panels.delete(key)}
function closePanel(key){openCompanies.value=openCompanies.value.filter(value=>value!==key);visited.value=visited.value.filter(value=>value!==key)}
async function canClose(){for(const panel of panels.values())if(await panel.canClose?.()===false)return false;return true}
defineExpose({canClose})
</script>
