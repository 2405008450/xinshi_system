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
  <el-col :xs="24" :md="8">
    <el-form-item label="文件类型二级" data-field-key="projectFileTypeLevel2">
      <el-select v-if="model.first === defaultType" v-model="second" clearable filterable
        :disabled="disabled" aria-label="文件类型二级" placeholder="请选择证件类型">
        <el-option v-for="name in documentTypes" :key="name" :value="name" :label="name" />
      </el-select>
      <el-input v-else v-model="second" :disabled="disabled" maxlength="255" clearable placeholder="请输入二级类型" />
    </el-form-item>
  </el-col>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({ defaultType: { type: String, required: true }, disabled: Boolean })
const model = defineModel({ type: Object, required: true })
const documentTypes = [
  '发票', '成绩单', '身份证', '户口本', '获奖证书', '营业执照', '出生证明', '银行流水',
  '毕业证/学位证', '结婚证/离婚证', '其余各类证明文件',
]
const customTypes = ref([])
const firstTypes = computed(() => [...new Set([props.defaultType, model.value.first, ...customTypes.value].filter(Boolean))])
const second = computed({
  get: () => model.value.second,
  set: value => { model.value = { ...model.value, second: value || '' } },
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
