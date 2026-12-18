<template>
  <DraggableFormDialog :model-value="modelValue" :title="`导入 API 用量 · ${endpoint?.name || ''}`" width="min(1120px, calc(100vw - 32px))" top="5vh" class="ai-api-import" append-to-body :close-on-click-modal="false" help-scope="none" @update:model-value="$emit('update:modelValue', $event)">
    <template v-if="step === 1">
      <ol class="guide">
        <li><b>OpenRouter</b>：Activity 页面导出 CSV（逐条明细即可，系统会按月份、项目、模型汇总）。</li>
        <li><b>Vertex / GCP</b>：Billing → Reports 导出 CSV，或 BigQuery 账单导出结果；Credits 列会自动与费用相抵。</li>
        <li><b>其他渠道或自己整理的表</b>：从 Excel 复制带表头的区域粘贴即可，列名能认出「月份、项目、模型、输入、输出、请求数、费用」。</li>
      </ol>
      <div class="pick">
        <label class="file-btn">选择 CSV 文件<input type="file" accept=".csv,.tsv,.txt,text/csv" @change="readFile" /></label>
        <span class="muted">{{ fileName || '或直接把内容粘贴到下面' }}</span>
      </div>
      <textarea v-model="text" class="paste" spellcheck="false" placeholder="generation_id,created_at,cost_total,tokens_prompt,tokens_completion,model_permaslug,app_name&#10;…"></textarea>
    </template>

    <template v-else>
      <section class="mapping">
        <div class="map-head"><b>列对应关系</b><span>已自动识别，可手动调整；共 {{ table.rows.length }} 行原始数据</span></div>
        <div class="map-grid">
          <label v-for="(label, field) in FIELD_LABELS" :key="field">
            <span>{{ label }}</span>
            <el-select v-model="map[field]" size="small" :placeholder="'不导入'">
              <el-option :value="-1" label="（不使用）" />
              <el-option v-for="(h, i) in table.header" :key="i" :value="i" :label="h || `第 ${i + 1} 列`" />
            </el-select>
          </label>
        </div>
        <div class="opts">
          <el-checkbox v-model="opts.byModel">按模型拆分</el-checkbox>
          <el-checkbox v-model="opts.netCredits" :disabled="map.credits < 0">抵扣与费用相抵</el-checkbox>
          <label>没有日期列时记入<el-date-picker v-model="opts.fallbackMonth" type="month" value-format="YYYY-MM" size="small" :clearable="false" style="width: 130px" /></label>
          <label>没有项目列时记为<el-input v-model="opts.defaultProject" size="small" maxlength="100" placeholder="项目名" style="width: 140px" /></label>
          <label>默认币种<el-select v-model="opts.currency" size="small" style="width: 90px"><el-option v-for="c in currencies" :key="c" :value="c" /></el-select></label>
        </div>
      </section>

      <el-table :data="result.items" size="small" max-height="calc(90vh - 430px)" class="preview" empty-text="没有可导入的数据，请检查列对应关系">
        <el-table-column label="月份" prop="month" width="86" />
        <el-table-column label="项目" min-width="150"><template #default="{ row }"><el-input v-model="row.project" size="small" maxlength="100" placeholder="未分配" /></template></el-table-column>
        <el-table-column v-if="opts.byModel" label="模型" prop="model" min-width="190" show-overflow-tooltip />
        <el-table-column label="输入 Token" width="110" align="right"><template #default="{ row }">{{ fmt(row.input_tokens) }}</template></el-table-column>
        <el-table-column label="输出 Token" width="110" align="right"><template #default="{ row }">{{ fmt(row.output_tokens) }}</template></el-table-column>
        <el-table-column label="请求数" width="90" align="right"><template #default="{ row }">{{ fmt(row.requests) }}</template></el-table-column>
        <el-table-column label="费用" width="120" align="right"><template #default="{ row }">{{ row.cost == null ? '—' : money(row.cost, row.currency) }}</template></el-table-column>
        <el-table-column label="原始行" prop="rows" width="70" align="right" />
      </el-table>
      <div class="summary">
        <span>汇总为 <b>{{ result.items.length }}</b> 条，覆盖 <b>{{ months.join('、') || '—' }}</b>，费用合计 <b>{{ moneyList(total) }}</b></span>
        <span v-if="result.rowLevel" class="hint">· 逐条明细，请求数按行数统计</span>
        <span v-if="result.skipped.length" class="warn">· {{ result.skipped.length }} 行缺少月份已跳过</span>
      </div>
      <el-checkbox v-model="replace" class="replace">替换这些月份已有的记录（每月重新导入时勾选，避免重复累计）</el-checkbox>
    </template>

    <template #footer>
      <div class="foot">
        <el-button v-if="step === 2" @click="step = 1">上一步</el-button>
        <span class="grow"></span>
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button v-if="step === 1" type="primary" :disabled="!text.trim()" @click="parse">识别</el-button>
        <el-button v-else type="primary" :loading="saving" :disabled="!result.items.length" @click="submit">导入 {{ result.items.length }} 条</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { FIELD_LABELS, aggregateUsage, autoMap, parseDelimited } from './aiApiImport'
import { money, moneyList, sumByCurrency } from './aiUsage'

const props = defineProps({ modelValue: Boolean, store: { type: Object, required: true }, endpoint: Object, month: String })
const emit = defineEmits(['update:modelValue', 'imported'])
const currencies = computed(() => props.store.options.currencies?.length ? props.store.options.currencies : ['USD', 'CNY'])
const step = ref(1)
const text = ref('')
const fileName = ref('')
const table = ref({ header: [], rows: [] })
const map = reactive({})
const opts = reactive({ byModel: true, netCredits: true, fallbackMonth: '', defaultProject: '', currency: 'USD' })
const replace = ref(true)
const saving = ref(false)
const result = ref({ items: [], skipped: [], rowLevel: false })

watch(() => props.modelValue, open => {
  if (!open) return
  step.value = 1; text.value = ''; fileName.value = ''; replace.value = true
  Object.assign(opts, { byModel: true, netCredits: true, fallbackMonth: props.month, defaultProject: '', currency: props.endpoint?.currency || 'USD' })
})

async function readFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (file.size > 20 * 1024 * 1024) { ElMessage.warning('文件超过 20MB，请先按月筛选后再导出'); return }
  fileName.value = file.name
  text.value = await file.text()
  event.target.value = ''
}
function parse() {
  table.value = parseDelimited(text.value)
  if (!table.value.header.length || !table.value.rows.length) { ElMessage.warning('没有识别到带表头的数据'); return }
  Object.assign(map, autoMap(table.value.header))
  step.value = 2
  recompute()
}
function recompute() {
  if (step.value !== 2) return
  result.value = aggregateUsage(table.value, { ...map }, { ...opts })
}
watch([map, opts], recompute, { deep: true })

const fmt = v => v == null ? '—' : Number(v).toLocaleString('zh-CN')
const months = computed(() => [...new Set(result.value.items.map(i => i.month))].sort())
const total = computed(() => sumByCurrency(result.value.items, i => i.cost))

async function submit() {
  if (replace.value) {
    const existing = props.store.usage.value.filter(u => u.endpoint_id === props.endpoint.id && months.value.includes(u.month)).length
    if (existing) {
      try { await ElMessageBox.confirm(`将替换「${props.endpoint.name}」在 ${months.value.join('、')} 的 ${existing} 条已有记录。`, '替换已有记录', { type: 'warning', confirmButtonText: '替换并导入' }) } catch { return }
    }
  }
  saving.value = true
  try {
    const source = fileName.value ? 'CSV' : '粘贴'
    const items = result.value.items.map(({ rows, ...i }) => ({ ...i, currency: currencies.value.includes(i.currency) ? i.currency : opts.currency, source, note: `${source}导入，${rows} 行汇总` }))
    const r = await props.store.saveUsage(props.endpoint.id, items, replace.value)
    ElMessage.success(`已导入 ${r.created} 条${r.deleted ? `，替换原有 ${r.deleted} 条` : ''}`)
    emit('update:modelValue', false)
    emit('imported', r)
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '导入失败') } finally { saving.value = false }
}
</script>

<style scoped>
.guide { margin: 0 0 12px; padding-left: 20px; font-size: 13px; line-height: 1.8; color: #475569; }
.pick { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
.file-btn { position: relative; display: inline-flex; align-items: center; height: 32px; padding: 0 14px; border-radius: 8px; background: #eef2ff; color: #4338ca; font-size: 13px; font-weight: 600; cursor: pointer; }
.file-btn input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
.muted { font-size: 12px; color: #94a3b8; }
.paste { width: 100%; box-sizing: border-box; min-height: 280px; resize: vertical; padding: 14px; border-radius: 12px; border: 1.5px dashed #c7cbe0; background: #fcfcfe; font: 12px/1.7 ui-monospace, SFMono-Regular, Consolas, monospace; outline: none; }
.paste:focus { border-style: solid; border-color: #6366f1; background: #fff; }
.mapping { margin-bottom: 12px; padding: 12px 14px; border-radius: 12px; background: #f6f7fb; }
.map-head { display: flex; align-items: baseline; gap: 10px; font-size: 13px; margin-bottom: 10px; }
.map-head span { font-size: 12px; color: #64748b; }
.map-grid { display: grid; gap: 8px 12px; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); }
.map-grid label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #475569; }
.opts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; margin-top: 12px; font-size: 12px; color: #475569; }
.opts label { display: inline-flex; align-items: center; gap: 6px; }
.summary { margin-top: 10px; font-size: 13px; color: #334155; }
.summary .hint { color: #64748b; margin-left: 6px; }
.summary .warn { color: #b45309; margin-left: 6px; }
.replace { margin-top: 8px; }
.foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
</style>

<style>
.ai-api-import.el-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.ai-api-import > .el-dialog__header, .ai-api-import > .el-dialog__footer { flex-shrink: 0; }
.ai-api-import > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.ai-api-import > .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: #fafbfd; }
</style>
