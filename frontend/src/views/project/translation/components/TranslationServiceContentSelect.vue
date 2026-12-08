<template>
  <div class="service-content-field">
    <el-select v-model="selection" multiple filterable allow-create default-first-option clearable placeholder="请选择项目子类型（可多选）">
      <el-option v-for="item in TRANSLATION_SERVICE_CONTENT_OPTIONS" :key="item" :label="item" :value="item" />
    </el-select>
    <el-input v-if="selection.includes('其他排版')" v-model="customText" clearable
      :maxlength="customTextLimit" placeholder="请补充其他排版的具体内容" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { TRANSLATION_SERVICE_CONTENT_OPTIONS, parseTranslationServiceContent, serializeTranslationServiceContent } from '@/utils/translationServiceContent'

const props = defineProps({ modelValue: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue'])
const parsed = computed(() => parseTranslationServiceContent(props.modelValue))
const selection = computed({
  get: () => parsed.value.selected,
  set: values => emit('update:modelValue', serializeTranslationServiceContent(values, parsed.value.customText)),
})
const customText = computed({
  get: () => parsed.value.customText,
  set: value => emit('update:modelValue', serializeTranslationServiceContent(selection.value, value)),
})
const customTextLimit = computed(() => Math.max(0, Math.min(200, 254 - serializeTranslationServiceContent(selection.value).length)))
</script>

<style scoped>
.service-content-field { display: grid; gap: 8px; width: 100%; min-width: 0; }
.service-content-field .el-select { width: 100%; }
</style>
