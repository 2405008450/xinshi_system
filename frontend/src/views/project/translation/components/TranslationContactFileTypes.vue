<template>
  <el-col :xs="24" :md="8">
    <el-form-item label="文件类型一级" data-field-key="projectFileTypeLevel1">
      <el-select :model-value="model.first" filterable allow-create default-first-option
        :disabled="disabled" aria-label="文件类型一级" placeholder="选择或输入新类型" @update:model-value="setFirst">
        <el-option v-for="name in firstTypes" :key="name" :value="name" :label="name" />
      </el-select>
      <small v-if="!disabled">输入新类型后按回车添加</small>
    </el-form-item>
  </el-col>
  <el-col v-if="!summary" :xs="24" :md="8">
    <el-form-item label="文件类型二级" data-field-key="projectFileTypeLevel2">
      <CertificateField v-if="model.first === defaultType" v-model="certificate" :disabled="disabled" hide-bank-variant
        entity-type="project" :entity-id="projectId" confirm-hint="保存项目后生成核实记录。" />
      <el-input v-else v-model="second" :disabled="disabled" maxlength="255" clearable placeholder="请输入二级类型" />
    </el-form-item>
    <el-form-item v-if="model.first === defaultType && second === '银行流水'" label="银行流水版本" data-field-key="bankVariant">
      <BankVariantSelect :model-value="model.variant" :disabled="disabled"
        @update:model-value="variant => model = { ...model, variant }" />
    </el-form-item>
  </el-col>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import CertificateField from '@/components/common/CertificateField.vue'
import BankVariantSelect from '@/components/common/BankVariantSelect.vue'
import { certificateSelection } from '@/utils/translationCertificate'

const props = defineProps({ summary:Boolean, projectId:String, defaultType: { type: String, required: true }, disabled: Boolean })
const model = defineModel({ type: Object, required: true })
const customTypes = ref([])
const firstTypes = computed(() => [...new Set([props.defaultType, model.value.first, ...customTypes.value].filter(Boolean))])
const second = computed({
  get: () => model.value.second,
  set: value => { model.value = { first: model.value.first, second: value || '' } },
})
const certificate = computed({
  get: () => certificateSelection({ ...model.value.certificate, category: second.value, variant: model.value.variant }),
  set: value => { model.value = { first: model.value.first, second: value?.category || '', variant: value?.variant, certificate: value } },
})

function setFirst(value) {
  const first = value?.trim()
  if (!first || first === model.value.first) return
  if ([...first].length > 255) return ElMessage.warning('文件类型一级最多填写 255 个字符')
  if (!firstTypes.value.includes(first)) customTypes.value.push(first)
  model.value = { first, second: '' }
}
</script>

<style scoped>
small { color: var(--el-text-color-secondary); line-height: 1.5; margin-top: 4px; }
</style>
