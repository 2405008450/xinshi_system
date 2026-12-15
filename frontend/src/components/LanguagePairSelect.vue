<template>
  <div ref="rootElement" class="language-pair-select">
    <div class="language-pair-select__row">
      <el-select-v2
        v-model="selectedPairs"
        :multiple="!single"
        filterable
        clearable
        collapse-tags
        collapse-tags-tooltip
        :max-collapse-tags="2"
        :placeholder="placeholder"
        :options="filteredLanguagePairOptions"
        :filter-method="filterLanguagePairs"
        :loading="loading"
        :disabled="loading || loadingFailed"
        :item-height="40"
        :fit-input-width="dropdownWidth"
        :append-to="selectPopperTarget"
        style="width: 100%"
        @visible-change="handleVisibleChange"
      >
        <template #default="{ item }">
          <div class="language-pair-option">
            <span class="language-pair-option__label">{{ item.label }}</span>
            <span v-if="item.shortLabel" class="language-pair-shortcut">{{ item.shortLabel }}</span>
            <el-tag v-if="item.isCustom" size="small" type="warning" class="new-language-tag">新</el-tag>
          </div>
        </template>
      </el-select-v2>
      <el-popover v-if="allowCreate" title="语种方向"
        v-model:visible="createVisible"
        trigger="click"
        placement="bottom-end"
        :width="520"
        popper-class="language-pair-create-popper"
      >
        <template #reference>
          <el-button :disabled="loading" title="新增翻译方向">新增方向</el-button>
        </template>
        <AppForm class="direction-create-form" label-position="top" @submit.prevent>
          <div class="direction-create-fields">
            <el-form-item label="原文语种">
              <el-select
                v-model="newDirection.source"
                filterable
                allow-create
                default-first-option
                clearable
                :loading="creating"
                placeholder="选择或输入原文语种"
              >
                <el-option v-for="language in languages" :key="language.id" :label="language.label" :value="language.label" />
              </el-select>
            </el-form-item>
            <span class="direction-create-arrow" aria-hidden="true">→</span>
            <el-form-item label="译文语种">
              <el-select
                v-model="newDirection.target"
                filterable
                allow-create
                default-first-option
                clearable
                :loading="creating"
                placeholder="选择或输入译文语种"
              >
                <el-option
                  v-for="language in languages"
                  :key="language.id"
                  :label="language.label"
                  :value="language.label"
                  :disabled="isSameLanguage(language.label, newDirection.source)"
                />
              </el-select>
            </el-form-item>
          </div>
          <div class="create-actions">
            <el-button :disabled="creating" @click="handleCreateCancel">取消</el-button>
            <el-button type="primary" :loading="creating" @click="handleCreateDirection">添加方向</el-button>
          </div>
        </AppForm>
      </el-popover>
      <QuickLanguageDirectionInput v-if="allowQuickInput" :single="single" :languages="languages" :model-value="modelValue" :disabled="loading || loadingFailed" :reset-key="hintResetKey" :add-direction="addQuickDirection" :remove-language="removeQuickLanguage" />
    </div>
    <el-button v-if="loadingFailed" link type="primary" @click="loadLanguages">重新加载语种</el-button>
    <details v-if="showHint" ref="hintDetails" class="language-pair-select__hint">
      <summary>翻译方向填写提示</summary>
      <p>{{ hintText }}</p>
      <slot name="hint" />
    </details>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import QuickLanguageDirectionInput from '@/components/common/QuickLanguageDirectionInput.vue'
import { buildLanguagePairOptions } from '@/utils/languagePairOptions'
import { ElMessage } from 'element-plus'
import { createProjectLanguage, deleteProjectLanguage, getProjectLanguages } from '@/api/projectLanguages'
import { normalizeDirectionLanguage } from '@/utils/quickLanguageDirections'
import { TRANSLATION_SERVICE_TASKS } from '@/utils/translationServiceContent'

import { certificateEnglishDirection, isChineseEnglish } from '@/utils/translationCertificate'
const props = defineProps({
  certificateClient: Boolean,
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '请选择一个或多个翻译方向' },
  showHint: { type: Boolean, default: true },
  single: Boolean,
  allowProofreading: Boolean,
  dropdownWidth: {type:[Boolean,Number],default:true},
  allowCreate: {type:Boolean,default:true},
  allowQuickInput: Boolean,
  hintResetKey: [Boolean, String, Number],
})

const emit = defineEmits(['update:modelValue'])
const languages = shallowRef([])
const searchKeyword = ref('')
const loading = ref(false)
const loadingFailed = ref(false)
const createVisible = ref(false)
const creating = ref(false)
const newDirection = ref({ source: '', target: '' })
const hintDetails = ref(null)
const rootElement = ref(null), selectPopperTarget = ref()
watch(() => props.hintResetKey, () => { if (hintDetails.value) hintDetails.value.open = false }, { flush: 'post' })

// 常用笔译方向固定前置；同一语种对按“简中译外语、外语译简中”相邻排列。
const COMMON_LANGUAGE_PAIR_CODES = [
  ['zh-CN', 'en-US'],
  ['en-US', 'zh-CN'],
  ['zh-CN', 'en-GB'],
  ['en-GB', 'zh-CN'],
  ['zh-CN', 'ja-JP'],
  ['ja-JP', 'zh-CN'],
  ['zh-CN', 'ko-KR'],
  ['ko-KR', 'zh-CN'],
  ['zh-CN', 'zh-TW'],
  ['zh-TW', 'zh-CN'],
  ['zh-CN', 'zh-HK'],
  ['zh-HK', 'zh-CN'],
  ['zh-CN', 'fr-FR'],
  ['fr-FR', 'zh-CN'],
  ['zh-CN', 'de-DE'],
  ['de-DE', 'zh-CN'],
  ['zh-CN', 'es-419'],
  ['es-419', 'zh-CN'],
  ['zh-CN', 'es-ES'],
  ['es-ES', 'zh-CN'],
  ['zh-CN', 'pt-BR'],
  ['pt-BR', 'zh-CN'],
  ['zh-CN', 'ru-RU'],
  ['ru-RU', 'zh-CN'],
  ['zh-CN', 'ar-MSA'],
  ['ar-MSA', 'zh-CN'],
  ['zh-CN', 'it-IT'],
  ['it-IT', 'zh-CN'],
  ['zh-CN', 'vi-VN'],
  ['vi-VN', 'zh-CN'],
  ['zh-CN', 'th-TH'],
  ['th-TH', 'zh-CN'],
  ['zh-CN', 'id-ID'],
  ['id-ID', 'zh-CN'],
  ['zh-CN', 'ms-MY'],
  ['ms-MY', 'zh-CN'],
]
const parseLanguagePairs = (value) => {
  if (!value) return []
  return [...new Set(String(value).split(/[；;，,、\n]+/).map((item) => item.trim()).filter(Boolean))]
}

const normalizeLanguageLabel = (value) => String(value || '').trim().replace(/\s+/g, ' ')
const comparableLanguageLabel = (value) => normalizeLanguageLabel(value).toLocaleLowerCase()
const isSameLanguage = (left, right) => (
  Boolean(comparableLanguageLabel(left)) && comparableLanguageLabel(left) === comparableLanguageLabel(right)
)

const catalogOptions = computed(() => buildLanguagePairOptions(languages.value, COMMON_LANGUAGE_PAIR_CODES, searchKeyword.value, {allowProofreading: props.allowProofreading}))
const filteredLanguagePairOptions = computed(() => {
  const options = catalogOptions.value
  const known = new Set(options.map(item => item.value))
  // 已选方向始终保留，包括历史目录项和当前搜索未命中的选项。
  const selected = parseLanguagePairs(props.modelValue).filter(value => !known.has(value))
    .map(value => ({label: value, value, shortLabel: ''}))
  const all = [...selected, ...options]
  if (!props.certificateClient) return all
  const active = parseLanguagePairs(props.modelValue).filter(isChineseEnglish)
  const preferred = active.length ? active : [known.has(certificateEnglishDirection)
    ? certificateEnglishDirection : all.find(item => isChineseEnglish(item.value))?.value]
  return all.filter(item => !isChineseEnglish(item.value) || preferred.includes(item.value))
    .map(item => isChineseEnglish(item.value) ? {...item, label:certificateEnglishDirection, shortLabel:''} : item)
})

const languageLabels = computed(() => new Set(languages.value.map(item => item.label)))
const isAllowedLanguagePair = value => {
  if (parseLanguagePairs(props.modelValue).includes(value)) return true
  if (props.allowProofreading && ['校对', '盖章'].includes(value)) return true
  const parts = value.split('→')
  return parts.length === 2 && parts[0] !== parts[1] && parts.every(part => languageLabels.value.has(part))
}
const selectedPairs = computed({
  get: () => props.single ? parseLanguagePairs(props.modelValue)[0] : parseLanguagePairs(props.modelValue),
  set: (values) => {
    const normalized = [...new Set((Array.isArray(values)?values:values?[values]:[]).map((item) => String(item).trim())
      .filter(isAllowedLanguagePair))]
    emit('update:modelValue', normalized.join('；'))
  },
})

const filterLanguagePairs = (query) => { searchKeyword.value = query || '' }
const handleVisibleChange = (visible) => {
  if (visible) selectPopperTarget.value = rootElement.value?.closest('.el-popover') || undefined
  if (!visible) searchKeyword.value = ''
}

const hintText = computed(() => loadingFailed.value
  ? '语种候选项加载失败，请点击重新加载'
  : props.allowProofreading
    ? '可选择“校对”“盖章”，也可与翻译方向组合；支持“中英”“中译英”等简称搜索，候选项最多显示200项'
    : '可输入“中英”“中译英”等简称搜索，候选项最多显示200项；语种目录由各类项目共享')

const loadLanguages = async () => {
  loading.value = true
  loadingFailed.value = false
  try {
    languages.value = (await getProjectLanguages()).filter(item => !TRANSLATION_SERVICE_TASKS.includes(item.label))
    loadingFailed.value = languages.value.length === 0
  } catch {
    languages.value = []
    loadingFailed.value = true
  } finally {
    loading.value = false
  }
}

const findLanguage = (label) => languages.value.find((item) => isSameLanguage(item.label, label))
const addLanguageLocally = (language) => {
  if (!findLanguage(language.label)) languages.value = [...languages.value, language]
  languages.value = [...languages.value].sort((a, b) => Number(a.isCustom) - Number(b.isCustom) || a.label.localeCompare(b.label, 'zh-CN'))
}
const ensureLanguage = async (label) => {
  const existing = findLanguage(label)
  if (existing) return existing
  const created = await createProjectLanguage(label)
  addLanguageLocally(created)
  return created
}
let quickGeneration = 0
watch(() => props.hintResetKey, () => { quickGeneration++ })
onBeforeUnmount(() => { quickGeneration++ })
const addQuickDirection = async (sourceValue, targetValue) => {
  const sourceLabel = normalizeLanguageLabel(sourceValue), targetLabel = normalizeLanguageLabel(targetValue)
  if (!sourceLabel || !targetLabel || isSameLanguage(sourceLabel, targetLabel)) throw new Error('请选择不同的原语言和目标语言')
  if ([sourceLabel,targetLabel].some(label => label.length > 100)) throw new Error('单个语种名称不能超过100个字符')
  if ([sourceLabel,targetLabel].some(label => TRANSLATION_SERVICE_TASKS.includes(label) || /[→；;,，、\r\n]/.test(label))) throw new Error('目标语种不能是服务项目，也不能包含箭头或列表分隔符')
  const current = quickGeneration, owner = localStorage.getItem('user_id')
  const valid = () => current === quickGeneration && owner === localStorage.getItem('user_id') && props.allowQuickInput
  const source = await ensureLanguage(sourceLabel)
  if (!valid()) return
  const target = await ensureLanguage(targetLabel)
  if (!valid()) return
  const pair = `${source.label}→${target.label}`
  selectedPairs.value = props.single ? pair : [...selectedPairs.value, pair]
}
const removeQuickLanguage = async label => {
  const language = findLanguage(label)
  if (!language) throw new Error('该语种不在当前目录中，请重新加载后重试')
  const current = quickGeneration, owner = localStorage.getItem('user_id')
  await deleteProjectLanguage(language.id)
  if (current !== quickGeneration || owner !== localStorage.getItem('user_id')) return
  // 先更新父表单，避免移除目录后已选的历史值被方向校验过滤掉。
  const key = normalizeDirectionLanguage(language.label)
  emit('update:modelValue', parseLanguagePairs(props.modelValue).filter(pair => !pair.split('→').some(part => normalizeDirectionLanguage(part) === key)).join('；'))
  languages.value = languages.value.filter(item => item.id !== language.id)
}
const resetCreateDirection = () => {
  newDirection.value = { source: '', target: '' }
}
const handleCreateCancel = () => {
  createVisible.value = false
  resetCreateDirection()
}
const handleCreateDirection = async () => {
  const sourceLabel = normalizeLanguageLabel(newDirection.value.source)
  const targetLabel = normalizeLanguageLabel(newDirection.value.target)
  if (!sourceLabel || !targetLabel) return ElMessage.warning('请选择或输入原文语种和译文语种')
  if ([sourceLabel, targetLabel].some(label => TRANSLATION_SERVICE_TASKS.includes(label))) {
    return ElMessage.warning('校对、盖章、润色、审核请在项目子类型中选择')
  }
  if (isSameLanguage(sourceLabel, targetLabel)) return ElMessage.warning('原文语种和译文语种不能相同')
  if (/[→；;,，、\r\n]/.test(sourceLabel) || /[→；;,，、\r\n]/.test(targetLabel)) {
    return ElMessage.warning('语种名称不能包含箭头或列表分隔符')
  }
  creating.value = true
  try {
    const source = await ensureLanguage(sourceLabel)
    const target = await ensureLanguage(targetLabel)
    const pair = `${source.label}→${target.label}`
    selectedPairs.value = props.single ? pair : [...selectedPairs.value, pair]
    resetCreateDirection()
    createVisible.value = false
    ElMessage.success('翻译方向已添加')
  } catch (error) {
    ElMessage.error(error?.detail || '新增翻译方向失败')
  } finally {
    creating.value = false
  }
}

onMounted(loadLanguages)
</script>

<style scoped>
.language-pair-select,
.language-pair-select__row { width: 100%; }
.language-pair-select__row { display: flex; gap: 8px; align-items: flex-start; }
.language-pair-select__hint { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.4; }
.language-pair-select__hint summary { cursor: pointer; width: fit-content; }
.language-pair-select__hint p { margin: 4px 0; }
.language-pair-option { display: flex; align-items: center; width: 100%; min-width: 0; }
.language-pair-option__label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.language-pair-shortcut { flex: none; margin-left: auto; padding-left: 12px; color: var(--el-text-color-secondary); font-size: 12px; }
.new-language-tag { flex: none; margin-left: 8px; }
.create-actions { display: flex; justify-content: flex-end; gap: 8px; }
.direction-create-fields { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: end; gap: 10px; }
.direction-create-fields :deep(.el-form-item) { margin-bottom: 16px; }
.direction-create-fields :deep(.el-select) { width: 100%; }
.direction-create-arrow { padding-bottom: 23px; color: var(--el-color-primary); font-size: 20px; font-weight: 700; }

@media (max-width: 600px) {
  .direction-create-fields { grid-template-columns: 1fr; gap: 0; }
  .direction-create-arrow { padding: 0 0 10px; text-align: center; }
}
</style>

<style>
.language-pair-create-popper { max-width: calc(100vw - 24px); }
</style>
