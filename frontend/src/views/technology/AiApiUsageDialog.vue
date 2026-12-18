<template>
  <DraggableFormDialog :model-value="modelValue" :title="`${monthText} 用量 · ${endpoint?.name || ''}`" width="min(1040px, calc(100vw - 32px))" top="6vh" class="ai-api-month" append-to-body :close-on-click-modal="false" help-scope="none" @update:model-value="$emit('update:modelValue', $event)">
    <div class="bar">
      <label>月份<el-date-picker v-model="editMonth" type="month" value-format="YYYY-MM" format="YYYY 年 MM 月" :clearable="false" size="small" style="width: 140px" @change="loadRows" /></label>
      <span class="muted">每行一个「项目 × 模型」；模型可留空表示整月合计。保存时整月替换。</span>
      <span class="grow"></span>
      <el-button size="small" @click="addRow">＋ 添加一行</el-button>
    </div>
    <el-table :data="rows" size="small" max-height="calc(88vh - 260px)" empty-text="本月还没有记录，点「添加一行」">
      <el-table-column label="项目" min-width="150"><template #default="{ row }"><el-select v-model="row.project" size="small" filterable allow-create default-first-option clearable placeholder="未分配"><el-option v-for="p in projectOptions" :key="p" :value="p" /></el-select></template></el-table-column>
      <el-table-column label="模型" min-width="170"><template #default="{ row }"><el-input v-model="row.model" size="small" maxlength="150" placeholder="可留空" /></template></el-table-column>
      <el-table-column label="输入 Token" width="130"><template #default="{ row }"><el-input-number v-model="row.input_tokens" size="small" :min="0" :controls="false" placeholder="—" /></template></el-table-column>
      <el-table-column label="输出 Token" width="130"><template #default="{ row }"><el-input-number v-model="row.output_tokens" size="small" :min="0" :controls="false" placeholder="—" /></template></el-table-column>
      <el-table-column label="请求数" width="110"><template #default="{ row }"><el-input-number v-model="row.requests" size="small" :min="0" :controls="false" placeholder="—" /></template></el-table-column>
      <el-table-column label="费用" width="130"><template #default="{ row }"><el-input-number v-model="row.cost" size="small" :precision="4" :controls="false" placeholder="—" /></template></el-table-column>
      <el-table-column label="币种" width="86"><template #default="{ row }"><el-select v-model="row.currency" size="small"><el-option v-for="c in currencies" :key="c" :value="c" /></el-select></template></el-table-column>
      <el-table-column width="52" align="center"><template #default="{ $index }"><el-button link type="danger" size="small" @click="rows.splice($index, 1)">删</el-button></template></el-table-column>
    </el-table>
    <div class="sum">合计：费用 <b>{{ moneyList(total) }}</b> · Token <b>{{ fmt(tokenTotal) }}</b> · 请求 <b>{{ fmt(requestTotal) }}</b></div>
    <template #footer>
      <div class="foot">
        <span class="grow"></span>
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存本月</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { moneyList, sumByCurrency } from './aiUsage'

const props = defineProps({ modelValue: Boolean, store: { type: Object, required: true }, endpoint: Object, month: String })
const emit = defineEmits(['update:modelValue', 'saved'])
const currencies = computed(() => props.store.options.currencies?.length ? props.store.options.currencies : ['USD', 'CNY'])
const editMonth = ref('')
const rows = ref([])
const original = ref([])
const saving = ref(false)
const monthText = computed(() => editMonth.value ? `${editMonth.value.slice(0, 4)} 年 ${Number(editMonth.value.slice(5))} 月` : '')
const split = t => (t || '').split(/[、,，;；\n]+/).map(s => s.trim()).filter(Boolean)
const projectOptions = computed(() => [...new Set([...split(props.endpoint?.projects), ...props.store.usage.value.map(u => u.project).filter(Boolean)])])

function loadRows() {
  original.value = props.store.usageOf(props.endpoint.id, editMonth.value)
  rows.value = original.value.map(u => ({ ...u }))
}
watch(() => props.modelValue, open => { if (open) { editMonth.value = props.month; loadRows(); if (!rows.value.length) addRow() } })
function addRow() {
  const first = split(props.endpoint?.projects)[0] || ''
  rows.value.push({ project: rows.value.length ? '' : first, model: '', input_tokens: null, output_tokens: null, requests: null, cost: null, currency: props.endpoint?.currency || 'USD', note: '' })
}

const fmt = v => v == null ? '—' : Number(v).toLocaleString('zh-CN')
const total = computed(() => sumByCurrency(rows.value, r => r.cost))
const tokenTotal = computed(() => props.store.tokens(rows.value))
const requestTotal = computed(() => rows.value.some(r => r.requests != null) ? rows.value.reduce((n, r) => n + (r.requests || 0), 0) : null)

async function submit() {
  const items = rows.value
    .filter(r => r.project || r.model || r.cost != null || r.input_tokens != null || r.output_tokens != null || r.requests != null)
    .map(r => ({ month: editMonth.value, project: (r.project || '').trim(), model: (r.model || '').trim(), input_tokens: r.input_tokens ?? null, output_tokens: r.output_tokens ?? null, requests: r.requests ?? null, cost: r.cost ?? null, currency: r.currency, source: r.source || '手动', note: r.note || '' }))
  saving.value = true
  try {
    if (items.length) await props.store.saveUsage(props.endpoint.id, items, true)
    else for (const u of original.value) await props.store.removeUsage(u.id)
    ElMessage.success('已保存')
    emit('saved')
    emit('update:modelValue', false)
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
</script>

<style scoped>
.bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; font-size: 13px; color: #334155; }
.bar label { display: inline-flex; align-items: center; gap: 8px; }
.muted { font-size: 12px; color: #94a3b8; }
.grow { flex: 1; }
.sum { margin-top: 10px; font-size: 13px; color: #334155; }
.foot { display: flex; align-items: center; gap: 8px; }
:deep(.el-input-number) { width: 100%; }
</style>
