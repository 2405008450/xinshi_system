<template>
  <DraggableFormDialog :model-value="modelValue" title="粘贴导入历史账单" width="min(1120px, calc(100vw - 32px))" top="5vh" class="ai-import-bills" append-to-body :close-on-click-modal="false" help-scope="none" @update:model-value="$emit('update:modelValue', $event)">
    <template v-if="step === 1">
      <ol class="guide">
        <li>打开服务商的账单历史页（如 Cursor、OpenAI、Anthropic 的 Billing / Invoices），<b>从第一行拖选到最后一行</b>复制。</li>
        <li>粘贴到下面，系统会识别套餐名、已付/未结、账单号和金额；没有日期的账单下一步按月推算。</li>
        <li>同一账号已存在的账单号会自动跳过，可以放心重复导入。</li>
      </ol>
      <textarea v-model="text" class="paste" spellcheck="false" placeholder="Cursor Pro&#10;已付&#10;XPOKBCOR-0015&#10;$20.00 USD&#10;…"></textarea>
      <div class="order">
        <span>页面上的顺序：</span>
        <el-radio-group v-model="order"><el-radio-button value="newest">最新在前（多数账单页）</el-radio-button><el-radio-button value="oldest">最早在前</el-radio-button></el-radio-group>
      </div>
    </template>

    <template v-else>
      <div v-if="datedImport" class="anchor dated">已从表格读取每笔账单的日期，并按时间从早到晚排列；「变更性质」等说明已写入备注。如有出入可直接修改。</div>
      <div v-else class="anchor">
        <div class="anchor-main">
          <span>最早一笔<b>订阅</b>账单的扣费日期</span>
          <el-date-picker v-model="anchorDate" type="date" value-format="YYYY-MM-DD" placeholder="如 2025-12-31" :clearable="false" />
          <el-button type="primary" plain :disabled="!anchorDate" @click="scheduleAll">按月推算全部</el-button>
        </div>
        <p>已按时间从早到晚排列。订阅账单逐月 +1，按量计费等随前一笔订阅。<b>中途断订过</b>：把恢复后第一笔的日期改对，再点该行的「从此行顺延」。</p>
      </div>
      <el-table :data="rows" size="small" max-height="calc(90vh - 330px)" class="rows" :row-class-name="rowClass">
        <el-table-column width="44" align="center">
          <template #header><el-checkbox :model-value="allChecked" :indeterminate="someChecked" @change="toggleAll" /></template>
          <template #default="{ row }"><el-checkbox v-model="row.checked" :disabled="row.duplicate" /></template>
        </el-table-column>
        <el-table-column label="#" width="44" type="index" />
        <el-table-column label="账单标题 / 对应套餐" min-width="240">
          <template #default="{ row }">
            <el-input v-model="row.plan_name" size="small" maxlength="100" />
            <small v-if="row.note" class="sub" :title="row.note">{{ row.note }}</small>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="118"><template #default="{ row }"><el-select v-model="row.kind" size="small"><el-option v-for="k in kinds" :key="k" :value="k" :label="k" /></el-select></template></el-table-column>
        <el-table-column label="状态" width="92"><template #default="{ row }"><el-select v-model="row.status" size="small"><el-option value="已付" /><el-option value="未结" /></el-select></template></el-table-column>
        <el-table-column label="账单号" min-width="140">
          <template #default="{ row }"><el-input v-model="row.invoice_no" size="small" maxlength="100" /><small v-if="row.duplicate" class="dup">已存在，跳过</small></template>
        </el-table-column>
        <el-table-column label="金额" width="150"><template #default="{ row }"><div class="amt"><el-input-number v-model="row.amount" size="small" :min="0" :precision="2" :controls="false" /><span>{{ row.currency }}</span></div></template></el-table-column>
        <el-table-column label="扣费日期" width="230">
          <template #default="{ row, $index }">
            <div class="date-cell">
              <el-date-picker v-model="row.bill_date" size="small" type="date" value-format="YYYY-MM-DD" placeholder="待推算" @change="row.month = row.bill_date ? row.bill_date.slice(0, 7) : ''" />
              <el-button link type="primary" size="small" :disabled="!row.bill_date" title="以本行日期为准，重新推算之后的所有行" @click="scheduleFrom($index)">从此行顺延</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <div class="summary">
        将导入 <b>{{ selected.length }}</b> 笔，合计 <b>{{ moneyList(selectedTotal) }}</b>
        <template v-if="months.length">，覆盖 {{ months[0] }} ~ {{ months[months.length - 1] }}</template>
        <span v-if="missingDate" class="warn">· {{ missingDate }} 笔还没有日期</span>
        <span v-if="gaps.length" class="gap">· 中间无订阅账单的月份：{{ gaps.join('、') }}</span>
      </div>
    </template>

    <template #footer>
      <div class="foot">
        <el-button v-if="step === 2" @click="step = 1">上一步</el-button>
        <span class="grow"></span>
        <el-button @click="$emit('update:modelValue', false)">取消</el-button>
        <el-button v-if="step === 1" type="primary" :disabled="!text.trim()" @click="parse">识别账单</el-button>
        <el-button v-else type="primary" :loading="saving" :disabled="!selected.length || missingDate > 0" @click="submit">导入 {{ selected.length }} 笔</el-button>
      </div>
    </template>
  </DraggableFormDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import { moneyList, parseBillText, scheduleBills, shiftMonth, signedAmount, sumByCurrency } from './aiUsage'

const props = defineProps({ modelValue: Boolean, store: { type: Object, required: true }, account: Object, existingInvoices: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue', 'imported'])
const kinds = computed(() => props.store.options.bill_kinds?.length > 1 ? props.store.options.bill_kinds : ['订阅', '升级补差', '按量计费', '试用', '退款', '其他'])
const PLAN_KINDS = ['订阅', '试用', '升级补差']

const step = ref(1)
const text = ref('')
const order = ref('newest')
const rows = ref([])
const anchorDate = ref('')
const saving = ref(false)

watch(() => props.modelValue, open => { if (open) { step.value = 1; text.value = ''; rows.value = []; anchorDate.value = props.account?.start_date || '' } })

function parse() {
  const parsed = parseBillText(text.value)
  if (!parsed.length) { ElMessage.warning('没有识别到账单，请确认复制内容包含金额，例如 $20.00 USD'); return }
  const dated = parsed.every(r => r.bill_date)
  const list = dated ? [...parsed].sort((a, b) => a.bill_date.localeCompare(b.bill_date)) : order.value === 'newest' ? parsed.reverse() : parsed
  const existing = new Set(props.existingInvoices)
  let lastPlan = props.account?.plan_name || ''
  rows.value = list.map(r => {
    const row = { ...r, month: r.month || '', bill_date: r.bill_date || null, duplicate: !!r.invoice_no && existing.has(r.invoice_no) }
    if (PLAN_KINDS.includes(row.kind)) lastPlan = row.plan_name
    else { row.note = [r.title, r.note].filter(Boolean).join('；').slice(0, 255); row.plan_name = lastPlan }
    row.checked = !row.duplicate
    return row
  })
  step.value = 2
  datedImport.value = dated
  if (!dated && anchorDate.value) scheduleAll()
}
const datedImport = ref(false)

function scheduleAll() {
  const first = rows.value.findIndex(r => r.kind === '订阅')
  rows.value = scheduleBills(rows.value, first < 0 ? 0 : first, anchorDate.value)
}
function scheduleFrom(index) { rows.value = scheduleBills(rows.value, index, rows.value[index].bill_date) }

const selected = computed(() => rows.value.filter(r => r.checked && !r.duplicate))
const allChecked = computed(() => rows.value.some(r => !r.duplicate) && rows.value.filter(r => !r.duplicate).every(r => r.checked))
const someChecked = computed(() => !allChecked.value && selected.value.length > 0)
function toggleAll(v) { rows.value.forEach(r => { if (!r.duplicate) r.checked = v }) }
const selectedTotal = computed(() => sumByCurrency(selected.value, signedAmount))
const missingDate = computed(() => selected.value.filter(r => !r.bill_date).length)
const months = computed(() => [...new Set(selected.value.map(r => r.month).filter(Boolean))].sort())
const gaps = computed(() => {
  const subs = new Set(selected.value.filter(r => r.kind === '订阅').map(r => r.month))
  const list = [...subs].sort()
  const out = []
  for (let i = 1; i < list.length; i++) for (let m = shiftMonth(list[i - 1], 1); m < list[i]; m = shiftMonth(m, 1)) out.push(m)
  return out.slice(0, 12)
})
const rowClass = ({ row }) => row.duplicate ? 'is-dup' : row.kind !== '订阅' ? 'is-extra' : ''

async function submit() {
  saving.value = true
  try {
    const items = selected.value.map(r => ({ month: r.month, bill_date: r.bill_date, plan_name: r.plan_name, kind: r.kind, invoice_no: r.invoice_no, status: r.status, amount: r.amount, currency: ['USD', 'CNY', 'HKD', 'EUR', 'JPY'].includes(r.currency) ? r.currency : 'USD', note: r.note || '' }))
    const result = await props.store.importBills(props.account.id, items)
    ElMessage.success(`已导入 ${result.created} 笔${result.skipped.length ? `，跳过重复 ${result.skipped.length} 笔` : ''}`)
    emit('update:modelValue', false)
    emit('imported', result)
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '导入失败') } finally { saving.value = false }
}
</script>

<style scoped>
.guide { margin: 0 0 12px; padding-left: 20px; font-size: 13px; line-height: 1.8; color: #475569; }
.paste { width: 100%; box-sizing: border-box; min-height: 300px; resize: vertical; padding: 14px; border-radius: 12px; border: 1.5px dashed #c7cbe0; background: #fcfcfe; font: 12px/1.7 ui-monospace, SFMono-Regular, Consolas, monospace; outline: none; }
.paste:focus { border-style: solid; border-color: #6366f1; background: #fff; }
.order { display: flex; align-items: center; gap: 10px; margin-top: 12px; font-size: 13px; color: #475569; }
.anchor { margin-bottom: 12px; padding: 12px 14px; border-radius: 12px; background: #eef2ff; }
.anchor-main { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 13px; color: #312e81; }
.anchor p { margin: 8px 0 0; font-size: 12px; color: #4b5563; }
.anchor.dated { font-size: 13px; color: #065f46; background: #ecfdf5; }
.sub { display: block; margin-top: 2px; font-size: 11px; color: #94a3b8; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dup { display: block; font-size: 11px; color: #b45309; }
.amt { display: flex; align-items: center; gap: 4px; }
.amt :deep(.el-input-number) { width: 96px; }
.amt span { font-size: 11px; color: #64748b; }
.date-cell { display: flex; align-items: center; gap: 4px; }
.date-cell :deep(.el-date-editor) { width: 130px; }
.rows :deep(.is-dup) { opacity: .5; }
.rows :deep(.is-extra) td { background: #fafbff; }
.summary { margin-top: 10px; font-size: 13px; color: #334155; }
.summary .warn { color: #b91c1c; margin-left: 6px; }
.summary .gap { color: #7c3aed; margin-left: 6px; }
.foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
</style>

<style>
.ai-import-bills.el-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.ai-import-bills > .el-dialog__header, .ai-import-bills > .el-dialog__footer { flex-shrink: 0; }
.ai-import-bills > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.ai-import-bills > .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: #fafbfd; }
</style>
