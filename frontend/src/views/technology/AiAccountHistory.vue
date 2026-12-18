<template>
  <el-drawer :model-value="modelValue" class="ai-history-drawer" size="min(760px, 100vw)" :with-header="false" append-to-body @update:model-value="$emit('update:modelValue', $event)">
    <div v-if="account" class="hd" :style="{ '--c': providerColor(account.provider) }">
      <header class="hd-head">
        <span class="logo">{{ initials(account.provider) }}</span>
        <div class="hd-title"><h3>{{ account.plan_name }}</h3><p>{{ account.provider }} · {{ account.account }}</p></div>
        <button type="button" class="close" aria-label="关闭" @click="$emit('update:modelValue', false)">✕</button>
      </header>

      <div class="hd-sum">
        <div><span>累计支出</span><b>{{ moneyList(total) }}</b></div>
        <div><span>账单</span><b>{{ bills.length }} 笔</b></div>
        <div><span>未结</span><b :class="{ warn: unpaid }">{{ unpaid }} 笔</b></div>
        <div><span>套餐调整</span><b>{{ Math.max(0, changes.length - 1) }} 次</b></div>
      </div>

      <nav class="hd-tabs">
        <button v-for="t in tabs" :key="t.value" type="button" :class="{ on: tab === t.value }" @click="tab = t.value">{{ t.label }}</button>
        <span class="grow"></span>
        <button v-if="tab === 'bills'" type="button" class="add ghost" title="周期内升到更贵的套餐时，原套餐按未使用天数折算退款" @click="openRefunds">升级折算退款</button>
        <button v-if="tab === 'bills'" type="button" class="add ghost" @click="importOpen = true">粘贴导入</button>
        <button v-if="tab !== 'changes'" type="button" class="add" @click="openBill()">＋ 新增账单</button>
        <template v-else>
          <button type="button" class="add ghost" :disabled="!bills.length" title="根据已录入的账单自动推导开始、升降级、断订与恢复" @click="openRebuild">按账单重建</button>
          <button type="button" class="add" @click="changeFormOpen = !changeFormOpen">{{ changeFormOpen ? '收起' : '＋ 补录变更' }}</button>
        </template>
      </nav>

      <div class="hd-body" v-loading="loading">
        <!-- 月度套餐 -->
        <template v-if="tab === 'months'">
          <div v-if="!months.length" class="empty">还没有账单或套餐记录</div>
          <ol v-else class="months">
            <li v-for="m in months" :key="m.month" :class="{ cur: m.month === month, paused: m.paused }">
              <div class="m-date"><b>{{ Number(m.month.slice(5)) }}月</b><span>{{ m.month.slice(0, 4) }}</span></div>
              <div class="m-body">
                <div class="m-plans">
                  <span v-for="p in m.plans" :key="p" class="plan">{{ p }}</span>
                  <span v-if="m.paused" class="stopped">停订</span>
                  <span v-else-if="!m.plans.length" class="muted">未登记</span>
                  <span v-if="m.inferred" class="muted" title="当月没有账单，按套餐变更记录推算">推算</span>
                </div>
                <div v-for="c in m.changes" :key="c.id" class="m-change" :class="eventClass(c)">{{ eventIcon(c) }} {{ c.effective_date.slice(5) }} {{ eventText(c) }}</div>
              </div>
              <div class="m-money">
                <b>{{ m.count ? moneyList(m.totals) : '—' }}</b>
                <small>{{ m.count ? `${m.count} 笔` : '无账单' }}<em v-if="m.unpaid"> · {{ m.unpaid }} 笔未结</em></small>
              </div>
            </li>
          </ol>
        </template>

        <!-- 账单记录 -->
        <template v-else-if="tab === 'bills'">
          <div v-if="refund.open" class="rebuild refund">
            <div class="rb-head">
              <b>升级折算退款 {{ refund.items.length ? `${refund.items.length} 笔` : '' }}</b>
              <span>周期内升到更贵的套餐时，原套餐按「未使用天数 ÷ 周期天数」退回；降级和续期不退款。保存后记为「退款」账单，从当月合计中扣除。</span>
            </div>
            <div v-if="!refund.items.length" class="empty">没有找到周期内升档的记录（需要订阅账单填了扣费日期）</div>
            <ol v-else class="rb-list">
              <li v-for="(r, i) in refund.items" :key="i" :class="{ dup: r.duplicate }">
                <el-checkbox v-model="r.checked" :disabled="r.duplicate" />
                <b>{{ r.bill_date }}</b>
                <span>{{ r.from.plan_name }} → {{ r.to.plan_name }}，已用 {{ r.used }}/{{ r.total }} 天</span>
                <em>{{ r.duplicate ? '已登记' : `-${money(r.amount, r.currency)}` }}</em>
              </li>
            </ol>
            <div class="rb-foot">
              <span v-if="refund.items.length" class="rf-sum">合计退款 <b>{{ moneyList(refundTotal) }}</b></span>
              <span class="grow"></span>
              <el-button size="small" @click="refund.open = false">关闭</el-button>
              <el-button size="small" type="primary" :loading="refund.saving" :disabled="!refundSelected.length" @click="submitRefunds">登记 {{ refundSelected.length }} 笔退款</el-button>
            </div>
          </div>
          <div class="bill-tools">
            <div class="seg"><button type="button" :class="{ on: billFilter === 'all' }" @click="billFilter = 'all'">全部</button><button type="button" :class="{ on: billFilter === 'unpaid' }" @click="billFilter = 'unpaid'">未结</button></div>
            <el-input v-model="billKeyword" clearable placeholder="搜索套餐、账单号、备注" class="bill-search" />
          </div>
          <div v-if="!visibleBills.length" class="empty">暂无账单</div>
          <ul v-else class="bills">
            <li v-for="b in visibleBills" :key="b.id" @click="openBill(b)">
              <div class="b-main">
                <div class="b-line">
                  <strong :title="b.plan_name">{{ b.plan_name || account.plan_name }}</strong>
                  <span class="tag" :class="b.status === '已付' ? 'paid' : 'unpaid'">{{ b.status }}</span>
                  <span v-if="b.kind !== '订阅'" class="tag kind">{{ b.kind }}</span>
                </div>
                <small>{{ b.invoice_no || '无账单号' }} · {{ b.bill_date || b.month }}<template v-if="b.note"> · {{ b.note }}</template></small>
              </div>
              <div class="b-amount" :class="{ refund: b.kind === '退款' }"><b>{{ b.kind === '退款' ? '-' : '' }}{{ money(b.amount, b.currency) }}</b><small>{{ b.currency }}</small></div>
              <span class="chev">›</span>
            </li>
          </ul>
        </template>

        <!-- 套餐变更 -->
        <template v-else>
          <div v-if="rebuild.open" class="rebuild">
            <div class="rb-head"><b>按账单推导出 {{ rebuild.items.length }} 条套餐记录</b><span>连续月份的套餐变化记为调整，账单中断{{ account.billing_cycle === '年付' ? '超过 12 个月' : '的月份' }}记为暂停，再次出现账单记为恢复。</span></div>
            <ol class="rb-list">
              <li v-for="(e, i) in rebuild.items" :key="i"><span class="tag" :class="eventClass(e)">{{ eventLabel(e) }}</span><b>{{ e.effective_date }}</b><span>{{ eventText(e) }}</span><em>{{ e.note }}</em></li>
            </ol>
            <div class="rb-foot">
              <el-radio-group v-model="rebuild.replace" size="small"><el-radio-button :value="true">替换现有 {{ changes.length }} 条记录</el-radio-button><el-radio-button :value="false">追加到现有记录</el-radio-button></el-radio-group>
              <span class="grow"></span>
              <el-button size="small" @click="rebuild.open = false">取消</el-button>
              <el-button size="small" type="primary" :loading="rebuild.saving" :disabled="!rebuild.items.length" @click="submitRebuild">确认保存</el-button>
            </div>
          </div>
          <AppForm v-if="changeFormOpen" ref="changeRef" :model="changeForm" :rules="changeRules" label-position="top" class="change-form">
            <div class="cf-row">
              <el-form-item label="事件" prop="event"><el-select v-model="changeForm.event"><el-option v-for="e in ['开始订阅', '调整', '暂停', '恢复']" :key="e" :value="e" :label="e === '暂停' ? '暂停（断订）' : e" /></el-select></el-form-item>
              <el-form-item label="生效日期" prop="effective_date"><el-date-picker v-model="changeForm.effective_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
              <el-form-item label="调整前套餐" prop="from_plan"><el-input v-model="changeForm.from_plan" maxlength="100" placeholder="首次订阅可不填" /></el-form-item>
              <el-form-item label="调整后套餐" prop="to_plan"><el-input v-model="changeForm.to_plan" maxlength="100" /></el-form-item>
              <el-form-item label="币种" prop="currency"><el-select v-model="changeForm.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" :label="c" /></el-select></el-form-item>
              <el-form-item label="调整前费用" prop="from_fee"><el-input-number v-model="changeForm.from_fee" :min="0" :precision="2" controls-position="right" /></el-form-item>
              <el-form-item label="调整后费用" prop="to_fee"><el-input-number v-model="changeForm.to_fee" :min="0" :precision="2" controls-position="right" /></el-form-item>
            </div>
            <el-form-item label="原因 / 备注" prop="note"><el-input v-model="changeForm.note" maxlength="500" placeholder="如 额度不够升级、项目结束降级" /></el-form-item>
            <div class="cf-foot"><el-button @click="changeFormOpen = false">取消</el-button><el-button type="primary" :loading="savingChange" @click="submitChange">保存</el-button></div>
          </AppForm>
          <div v-if="!changes.length" class="empty">暂无套餐变更记录</div>
          <ol v-else class="timeline">
            <li v-for="c in changes" :key="c.id">
              <i class="node" :class="eventClass(c)"></i>
              <div class="t-body">
                <div class="t-line">
                  <b>{{ c.effective_date }}</b>
                  <span class="tag" :class="eventClass(c)">{{ eventLabel(c) }}</span>
                  <button type="button" class="del" title="删除这条记录" @click="removeChange(c)">删除</button>
                </div>
                <div class="t-plan">
                  <template v-if="c.event === '暂停'"><span class="old">{{ c.to_plan }}</span><span class="stopped">停订</span></template>
                  <template v-else>
                    <template v-if="c.from_plan && c.from_plan !== c.to_plan"><span class="old">{{ c.from_plan }}</span><span class="arrow">→</span></template>
                    <strong>{{ c.to_plan }}</strong>
                  </template>
                </div>
                <small>
                  <template v-if="c.event !== '暂停' && c.from_plan && c.from_fee !== c.to_fee">{{ feeText(c.from_fee, c.currency, c.from_cycle) }} → </template>{{ c.event === '暂停' ? '停止扣费' : feeText(c.to_fee, c.currency, c.to_cycle) }}
                  <template v-if="c.note"> · {{ c.note }}</template>
                </small>
              </div>
            </li>
          </ol>
        </template>
      </div>
    </div>
    <AiBillDialog v-model="billOpen" :store="store" :account="account" :bill="editingBill" :month="month" :plans="planNames" />
    <AiBillImport v-model="importOpen" :store="store" :account="account" :existing-invoices="bills.map(b => b.invoice_no).filter(Boolean)" @imported="afterImport" />
  </el-drawer>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import AiBillDialog from './AiBillDialog.vue'
import AiBillImport from './AiBillImport.vue'
import { deriveTimeline, money, moneyList, monthlyPlans, providerColor, prorationRefunds, signedAmount, sumByCurrency } from './aiUsage'

const props = defineProps({ modelValue: Boolean, store: { type: Object, required: true }, account: Object, month: String, initialTab: { type: String, default: 'months' } })
defineEmits(['update:modelValue'])

const tabs = [{ value: 'months', label: '月度套餐' }, { value: 'bills', label: '账单记录' }, { value: 'changes', label: '套餐变更' }]
const tab = ref('months')
const bills = ref([])
const changes = ref([])
const loading = ref(false)
const initials = name => (name || '?').split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()

async function load() {
  if (!props.account) return
  loading.value = true
  try {
    const data = await props.store.history(props.account.id)
    bills.value = data.bills
    changes.value = data.changes
  } catch (e) { ElMessage.error(e?.response?.data?.detail || '读取历史失败') } finally { loading.value = false }
}
watch(() => [props.modelValue, props.account?.id], ([open]) => { if (open) { tab.value = props.initialTab; rebuild.open = false; refund.open = false; changeFormOpen.value = false; load() } }, { immediate: true })
watch(() => props.store.historyVersion.value, () => { if (props.modelValue) load() })

const total = computed(() => sumByCurrency(bills.value, signedAmount))
const unpaid = computed(() => bills.value.filter(b => b.status === '未结').length)
const latestMonth = computed(() => [props.month, ...bills.value.map(b => b.month)].reduce((a, b) => a > b ? a : b))
const months = computed(() => monthlyPlans(bills.value, changes.value, latestMonth.value))
const planNames = computed(() => [...new Set([...changes.value.flatMap(c => [c.from_plan, c.to_plan]), ...bills.value.map(b => b.plan_name)].filter(Boolean))])

const billFilter = ref('all')
const billKeyword = ref('')
const visibleBills = computed(() => {
  const k = billKeyword.value.trim().toLowerCase()
  return bills.value.filter(b => billFilter.value === 'all' || b.status === '未结')
    .filter(b => !k || [b.plan_name, b.invoice_no, b.note, b.kind].join(' ').toLowerCase().includes(k))
})
const billOpen = ref(false)
const editingBill = ref(null)
function openBill(b = null) { editingBill.value = b; billOpen.value = true }

const feeText = (fee, currency, cycle) => fee == null ? '费用未填' : `${money(fee, currency)}${cycle === '年付' ? '/年' : cycle === '月付' ? '/月' : ''}`
const monthly = (fee, cycle) => fee == null ? null : cycle === '年付' ? fee / 12 : fee
const trend = c => {
  const a = monthly(c.from_fee, c.from_cycle), b = monthly(c.to_fee, c.to_cycle)
  return a == null || b == null || a === b ? 'same' : b > a ? 'up' : 'down'
}
const trendLabel = c => ({ up: '升级', down: '降级', same: '调整' })[trend(c)]
const eventClass = c => c.event === '开始订阅' ? 'start' : c.event === '暂停' ? 'pause' : c.event === '恢复' ? 'resume' : trend(c)
const eventLabel = c => c.event === '调整' ? trendLabel(c) : c.event === '暂停' ? '断订' : c.event
const eventIcon = c => ({ 开始订阅: '▶', 暂停: '⏸', 恢复: '⏵' })[c.event] || '⇄'
const eventText = c => c.event === '开始订阅' ? `开始订阅 ${c.to_plan}` : c.event === '暂停' ? `断订（原 ${c.to_plan}）`
  : c.event === '恢复' ? `恢复订阅 ${c.from_plan && c.from_plan !== c.to_plan ? `${c.from_plan} → ` : ''}${c.to_plan}` : `${c.from_plan} → ${c.to_plan}`

// 升级折算退款
const refund = reactive({ open: false, items: [], saving: false })
const refundSelected = computed(() => refund.items.filter(r => r.checked && !r.duplicate))
const refundTotal = computed(() => sumByCurrency(refundSelected.value, r => r.amount))
function openRefunds() {
  refund.items = prorationRefunds(bills.value, { cycle: props.account.billing_cycle }).map(r => ({ ...r, checked: !r.duplicate }))
  refund.open = true
}
async function submitRefunds() {
  refund.saving = true
  try {
    const items = refundSelected.value.map(({ bill_date, month, plan_name, kind, status, invoice_no, amount, currency, note }) => ({ bill_date, month, plan_name, kind, status, invoice_no, amount, currency, note }))
    const r = await props.store.importBills(props.account.id, items)
    refund.open = false
    ElMessage.success(`已登记 ${r.created} 笔折算退款`)
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { refund.saving = false }
}

// 导入与重建
const importOpen = ref(false)
const rebuild = reactive({ open: false, items: [], replace: true, saving: false })
const thisMonth = () => new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 7)
function openRebuild() {
  rebuild.items = deriveTimeline(bills.value, { cycle: props.account.billing_cycle, today: props.account.status === '已停用' ? thisMonth() : null })
  rebuild.replace = true
  rebuild.open = true
  changeFormOpen.value = false
}
async function afterImport() {
  await load()
  tab.value = 'changes'
  openRebuild()
}
async function submitRebuild() {
  if (rebuild.replace && changes.value.length) {
    try { await ElMessageBox.confirm(`将删除现有 ${changes.value.length} 条套餐变更记录，改为按账单推导的 ${rebuild.items.length} 条。账单和账号当前信息不受影响。`, '替换套餐历史', { type: 'warning' }) } catch { return }
  }
  rebuild.saving = true
  try {
    await props.store.rebuildTimeline(props.account.id, rebuild.items, rebuild.replace)
    rebuild.open = false
    ElMessage.success('套餐历史已更新')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { rebuild.saving = false }
}

const changeFormOpen = ref(false)
const changeRef = ref()
const savingChange = ref(false)
const changeForm = reactive({})
const changeRules = { effective_date: [{ required: true, message: '请选择生效日期', trigger: 'change' }], to_plan: [{ required: true, message: '请填写调整后套餐', trigger: 'blur' }] }
watch(changeFormOpen, open => {
  if (!open) return
  const a = props.account
  Object.assign(changeForm, { event: '调整', effective_date: null, from_plan: a.plan_name, to_plan: a.plan_name, from_fee: a.fee, to_fee: a.fee, currency: a.currency, from_cycle: '', to_cycle: a.billing_cycle, note: '' })
})
async function submitChange() {
  try { await changeRef.value.validate() } catch { return }
  savingChange.value = true
  try {
    const data = { ...changeForm, from_plan: changeForm.event === '开始订阅' ? '' : changeForm.from_plan, from_cycle: changeForm.event === '开始订阅' ? '' : changeForm.to_cycle }
    await props.store.addPlanChange(props.account.id, data)
    changeFormOpen.value = false
    ElMessage.success('已补录')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { savingChange.value = false }
}
async function removeChange(c) {
  try { await ElMessageBox.confirm(`删除 ${c.effective_date} 的套餐记录？不影响账号当前信息和账单。`, '删除套餐变更', { type: 'warning', confirmButtonText: '删除' }) } catch { return }
  try { await props.store.removePlanChange(c.id); ElMessage.success('已删除') } catch { ElMessage.error('删除失败') }
}
</script>

<style scoped>
.hd { --c: #000; height: 100%; display: flex; flex-direction: column; color: #0b1020; font-variant-numeric: tabular-nums; }
button { font: inherit; cursor: pointer; }
h3, p { margin: 0; }
.hd-head { position: relative; display: flex; align-items: center; gap: 12px; padding: 22px 24px 16px; }
.hd-head::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 4px; background: var(--c); }
.logo { flex: none; width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; color: #fff; font-weight: 700; background: var(--c); }
.hd-title { flex: 1; min-width: 0; }
.hd-title h3 { font-size: 18px; }
.hd-title p { margin-top: 2px; font-size: 13px; color: #64748b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.close { width: 34px; height: 34px; border-radius: 10px; border: 1px solid #e7eaf0; background: #fff; color: #64748b; }
.hd-sum { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; padding: 0 24px 16px; }
.hd-sum div { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border-radius: 12px; background: #f6f7fb; min-width: 0; }
.hd-sum span { font-size: 12px; color: #64748b; }
.hd-sum b { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.hd-sum b.warn { color: #b45309; }
.hd-tabs { display: flex; align-items: center; gap: 4px; padding: 0 24px; border-bottom: 1px solid #e7eaf0; }
.hd-tabs > button:not(.add) { border: 0; background: transparent; padding: 10px 12px; font-size: 14px; color: #64748b; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.hd-tabs > button.on { color: #0b1020; font-weight: 600; border-bottom-color: #4f46e5; }
.grow { flex: 1; }
.add { border: 0; padding: 6px 12px; border-radius: 8px; background: #eef2ff; color: #4338ca; font-size: 13px; font-weight: 600; }
.add.ghost { background: #fff; box-shadow: inset 0 0 0 1px #c7d2fe; margin-right: 6px; }
.add:disabled { opacity: .5; cursor: not-allowed; }
.stopped { padding: 2px 10px; border-radius: 999px; font-size: 12px; color: #64748b; background: repeating-linear-gradient(135deg, #f1f5f9 0 6px, #e2e8f0 6px 12px); }
.months li.paused .m-date b { color: #94a3b8; }
.m-change.pause { color: #64748b; } .m-change.resume, .m-change.start { color: #4338ca; }
.tag.pause { color: #475569; background: #e2e8f0; }
.tag.resume { color: #0369a1; background: #e0f2fe; }
.node.pause { border-color: #94a3b8; background: #e2e8f0; }
.node.resume { background: #e0f2fe; }
.rebuild { margin-bottom: 18px; padding: 14px 16px; border-radius: 12px; background: #f5f3ff; border: 1px dashed #c4b5fd; }
.rb-head { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
.rb-head span { font-size: 12px; color: #6b7280; }
.rb-list { list-style: none; margin: 10px 0; padding: 0; display: flex; flex-direction: column; gap: 6px; max-height: 260px; overflow-y: auto; }
.rb-list li { display: flex; align-items: center; gap: 8px; font-size: 13px; padding: 6px 8px; border-radius: 8px; background: #fff; }
.rb-list em { margin-left: auto; font-style: normal; font-size: 11px; color: #94a3b8; }
.rb-foot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.rebuild.refund { background: #f0fdf4; border-color: #86efac; }
.rebuild.refund .rb-list em { color: #047857; font-weight: 600; font-size: 13px; }
.rebuild.refund .rb-list li.dup { opacity: .55; }
.rebuild.refund .empty { padding: 16px 0; }
.rf-sum { font-size: 13px; color: #065f46; }
.hd-body { flex: 1; min-height: 0; overflow-y: auto; padding: 16px 24px 24px; }
.empty { padding: 48px 0; text-align: center; color: #94a3b8; font-size: 13px; }
.muted { font-size: 12px; color: #94a3b8; }

.months { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.months li { display: grid; grid-template-columns: 56px 1fr auto; gap: 14px; align-items: center; padding: 12px 10px; border-bottom: 1px solid #f1f3f8; border-radius: 10px; }
.months li.cur { background: #eef2ff; }
.m-date { display: flex; flex-direction: column; }
.m-date b { font-size: 15px; }
.m-date span { font-size: 11px; color: #94a3b8; }
.m-plans { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.plan { padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; color: #fff; background: var(--c); }
.m-change { margin-top: 4px; font-size: 12px; color: #7c3aed; }
.m-money { text-align: right; display: flex; flex-direction: column; }
.m-money b { font-size: 14px; }
.m-money small { font-size: 12px; color: #64748b; }
.m-money em { font-style: normal; color: #b45309; }

.bill-tools { display: flex; justify-content: space-between; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: #f6f7fb; }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: #64748b; }
.seg button.on { background: #fff; color: #0b1020; font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.bill-search { width: 260px; }
.bills { list-style: none; margin: 0; padding: 0; }
.bills li { display: flex; align-items: center; gap: 14px; padding: 12px 6px; border-bottom: 1px solid #f1f3f8; cursor: pointer; border-radius: 8px; }
.bills li:hover { background: #fafbfd; }
.b-main { flex: 1; min-width: 0; }
.b-line { display: flex; align-items: center; gap: 8px; min-width: 0; }
.b-line strong { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.b-main small { display: block; margin-top: 2px; font-size: 12px; color: #64748b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { flex: none; padding: 1px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag.paid { color: #15803d; background: #f0fdf4; box-shadow: inset 0 0 0 1px #bbf7d0; }
.tag.unpaid { color: #b45309; background: #fffbeb; box-shadow: inset 0 0 0 1px #fde68a; }
.tag.kind { color: #0369a1; background: #e0f2fe; }
.tag.start { color: #4338ca; background: #eef2ff; }
.tag.up { color: #b91c1c; background: #fef2f2; }
.tag.down { color: #047857; background: #ecfdf5; }
.tag.same { color: #475569; background: #f1f5f9; }
.b-amount { text-align: right; display: flex; flex-direction: column; }
.b-amount b { font-size: 14px; }
.b-amount small { font-size: 11px; color: #94a3b8; }
.b-amount.refund b { color: #047857; }
.chev { color: #cbd5e1; font-size: 20px; }

.timeline { list-style: none; margin: 0; padding: 0 0 0 8px; }
.timeline li { position: relative; display: flex; gap: 14px; padding-bottom: 20px; }
.timeline li::before { content: ''; position: absolute; left: 5px; top: 14px; bottom: 0; width: 2px; background: #e7eaf0; }
.timeline li:last-child::before { display: none; }
.node { flex: none; width: 12px; height: 12px; margin-top: 4px; border-radius: 50%; background: #fff; border: 3px solid var(--c); z-index: 1; }
.node.start { background: var(--c); }
.t-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.t-line { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.del { margin-left: auto; border: 0; background: transparent; color: #94a3b8; font-size: 12px; }
.del:hover { color: #dc2626; }
.t-plan { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 15px; }
.old { color: #94a3b8; text-decoration: line-through; }
.arrow { color: #94a3b8; }
.t-body small { font-size: 12px; color: #64748b; }
.change-form { margin-bottom: 18px; padding: 14px 16px 4px; border-radius: 12px; background: #f6f7fb; }
.cf-row { display: grid; gap: 0 14px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.cf-row :deep(.el-select), .cf-row :deep(.el-input-number), .cf-row :deep(.el-date-editor) { width: 100%; }
.cf-foot { display: flex; justify-content: flex-end; gap: 8px; padding-bottom: 12px; }
@media (max-width: 600px) { .hd-sum { grid-template-columns: repeat(2, 1fr); } .cf-row { grid-template-columns: minmax(0, 1fr); } .bill-search { width: 100%; } }
</style>

<style>
.ai-history-drawer .el-drawer__body { padding: 0; }
</style>
