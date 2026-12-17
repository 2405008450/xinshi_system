<template>
  <div class="acc">
    <div v-if="store.error.value" class="acc-error">
      <span>{{ store.error.value }}</span><button type="button" @click="store.loadAccounts()">重试</button>
    </div>

    <div class="grid">
      <!-- 月费趋势 -->
      <section class="card span-2">
        <header class="card-head">
          <div><h3>近六个月月费</h3><p>以「月费记录」中实际记账金额为准；本月未记账的账号按预估补足显示为浅色</p></div>
          <div v-if="currencies.length > 1" class="seg">
            <button v-for="c in currencies" :key="c" type="button" :class="{ on: currency === c }" @click="currency = c">{{ c }}</button>
          </div>
        </header>
        <div class="bars">
          <button v-for="p in feeTrend" :key="p.month" type="button" class="bar-col" :class="{ active: p.month === month }" @click="$emit('update:month', p.month)">
            <span class="bar-value">{{ p.actual || p.expected ? money(p.actual + p.expected, currency) : '—' }}</span>
            <span class="bar-track">
              <span class="bar-stack" :style="{ height: feeHeight(p.actual + p.expected) }">
                <i v-if="p.expected" class="bar-est" :style="{ flexGrow: p.expected }"></i>
                <i v-if="p.actual" class="bar-act" :style="{ flexGrow: p.actual }"></i>
              </span>
            </span>
            <span class="bar-label">{{ shortMonth(p.month) }}</span>
          </button>
        </div>
      </section>

      <!-- 付款人 -->
      <section class="card">
        <header class="card-head"><div><h3>付款人与支付方式</h3><p>使用中账号的月费（年付按 12 个月折算）</p></div></header>
        <ul v-if="payers.length" class="payers">
          <li v-for="p in payers" :key="p.name">
            <span class="avatar" :style="{ background: avatarColor(p.name) }">{{ p.name === '未登记' ? '?' : p.name.slice(-2) }}</span>
            <div class="payer-body">
              <div class="payer-line"><strong>{{ p.name }}</strong><b>{{ moneyList(p.totals) }}</b></div>
              <small>{{ p.count }} 个账号 · {{ p.methods.join('、') }}</small>
            </div>
          </li>
        </ul>
        <div v-else class="mini-empty">暂无使用中的付费账号</div>
      </section>

      <!-- 账号列表 -->
      <section class="card span-3">
        <header class="card-head">
          <div><h3>订阅账号</h3><p>共 {{ filtered.length }} 个 · {{ monthLabel }}月费记录在每张卡片底部</p></div>
          <div class="tools">
            <el-input v-model="keyword" clearable placeholder="搜索账号、套餐、使用人、项目" class="search" />
            <div class="seg">
              <button v-for="s in statusTabs" :key="s.value" type="button" :class="{ on: status === s.value }" @click="status = s.value">{{ s.label }}<span>{{ s.count }}</span></button>
            </div>
            <button type="button" class="btn-line sm" :disabled="!pendingVisible.length || batching" @click="recordAll">
              按预估记账{{ pendingVisible.length ? `（${pendingVisible.length}）` : '' }}
            </button>
          </div>
        </header>

        <div v-if="store.loading.value && !store.loaded.value" class="mini-empty">正在读取订阅账号…</div>
        <div v-else-if="!store.accounts.value.length" class="acc-empty">
          <h4>还没有登记订阅账号</h4>
          <p>登记 ChatGPT、Claude、Gemini 等订阅的登录账号、密码、验证方式、月费和付款人，之后每月一键记账统计费用。</p>
          <button type="button" class="btn-dark" @click="openEditor()">新增第一个账号</button>
        </div>
        <div v-else-if="!filtered.length" class="mini-empty">没有符合条件的账号</div>
        <div v-else class="tiles">
          <article v-for="a in filtered" :key="a.id" class="tile" :class="{ off: a.status !== '使用中' }" :style="{ '--c': providerColor(a.provider) }">
            <header>
              <span class="logo">{{ initials(a.provider) }}</span>
              <div class="tile-name"><strong :title="a.plan_name">{{ a.plan_name }}</strong><small>{{ a.provider }}{{ a.seats > 1 ? ` · ${a.seats} 席` : '' }}</small></div>
              <span class="tag" :class="a.status === '使用中' ? 'tag-on' : 'tag-off'">{{ a.status }}</span>
              <button type="button" class="icon-btn" title="编辑" @click="openEditor(a)">✎</button>
            </header>

            <dl class="cred">
              <div><dt>账号</dt><dd><span class="mono" :title="a.account">{{ a.account }}</span><button type="button" class="mini" @click="copy(a.account, '账号')">复制</button></dd></div>
              <div><dt>密码</dt><dd>
                <span class="mono">{{ shown[a.id] ? store.passwords[a.id] || '（未填写）' : (a.has_password ? '••••••••••' : '（未填写）') }}</span>
                <template v-if="a.has_password">
                  <button type="button" class="mini" @click="toggle(a)">{{ shown[a.id] ? '隐藏' : '显示' }}</button>
                  <button type="button" class="mini" @click="copyPassword(a)">复制</button>
                </template>
              </dd></div>
              <div><dt>登录</dt><dd><span class="pill">{{ a.login_method }}</span><span v-if="a.verification" class="pill pill-2fa" :title="a.verification">🔐 {{ a.verification }}</span></dd></div>
            </dl>

            <div class="fee">
              <div>
                <b>{{ a.fee == null ? '未填写' : money(a.fee, a.currency) }}</b><span>/ {{ a.billing_cycle === '年付' ? '年' : '月' }}</span>
                <small v-if="a.billing_cycle === '年付' && a.monthly_fee != null">折合 {{ money(a.monthly_fee, a.currency) }}/月</small>
              </div>
              <div class="pay">
                <span class="pill">{{ a.payment_method }}</span>
                <span v-if="a.payer_name" class="payer">👤 {{ a.payer_name }}</span>
                <span v-if="a.renewal_day" class="muted">每月 {{ a.renewal_day }} 日扣费</span>
              </div>
            </div>

            <div v-if="a.users || a.projects" class="tile-foot">
              <span v-for="p in split(a.projects)" :key="'p' + p" class="proj">{{ p }}</span>
              <span v-if="a.users" class="muted">使用人：{{ a.users }}</span>
            </div>

            <footer class="charge" :class="chargeState(a)">
              <template v-if="store.billsOf(a.id).length">
                <span>✓ {{ monthLabel }} {{ store.billsOf(a.id).length }} 笔 <b>{{ moneyList(sumByCurrency(store.billsOf(a.id), signedAmount)) }}</b><em v-if="store.billsOf(a.id).some(b => b.status === '未结')" class="unpaid">含未结</em></span>
              </template>
              <span v-else-if="a.status === '使用中'">{{ monthLabel }}待记账{{ a.monthly_fee != null ? `，预估 ${money(a.monthly_fee, a.currency)}` : '' }}</span>
              <span v-else>已停用</span>
              <span class="charge-actions">
                <button type="button" class="mini" @click="openHistory(a)">套餐与账单</button>
                <button type="button" class="mini" :class="{ strong: chargeState(a) === 'todo' }" @click="openBill(a)">记账</button>
              </span>
            </footer>
          </article>
        </div>
      </section>
    </div>

    <!-- 账号编辑 -->
    <DraggableFormDialog v-model="editorVisible" :title="editing ? '编辑订阅账号' : '新增订阅账号'" width="min(880px, calc(100vw - 32px))" top="5vh" class="ai-account-dialog" append-to-body :close-on-click-modal="false" help-scope="none">
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top" class="acc-form">
        <h5>基本信息</h5>
        <div class="row">
          <el-form-item label="服务商" prop="provider"><el-select v-model="form.provider" filterable allow-create default-first-option placeholder="选择或输入"><el-option v-for="p in store.options.providers" :key="p" :value="p" :label="p" /></el-select></el-form-item>
          <el-form-item label="套餐名称" prop="plan_name"><el-input v-model="form.plan_name" placeholder="如 ChatGPT Plus、Claude Max 5x" maxlength="100" /></el-form-item>
          <el-form-item label="状态" prop="status"><el-radio-group v-model="form.status"><el-radio-button value="使用中">使用中</el-radio-button><el-radio-button value="已停用">已停用</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="席位数" prop="seats"><el-input-number v-model="form.seats" :min="1" :max="10000" controls-position="right" /></el-form-item>
        </div>
        <h5>登录信息</h5>
        <div class="row">
          <el-form-item label="登录账号" prop="account"><el-input v-model="form.account" placeholder="邮箱或用户名" maxlength="255" /></el-form-item>
          <el-form-item label="密码" prop="password"><el-input v-model="form.password" type="password" show-password autocomplete="new-password" :placeholder="editing && !passwordLoaded ? '正在读取…' : '第三方登录可不填'" maxlength="500" /></el-form-item>
          <el-form-item label="登录方式" prop="login_method"><el-select v-model="form.login_method" filterable allow-create default-first-option><el-option v-for="m in store.options.login_methods" :key="m" :value="m" :label="m" /></el-select></el-form-item>
          <el-form-item label="二次验证" prop="verification"><el-input v-model="form.verification" placeholder="如 Authenticator（张三手机）、短信 138****、无" maxlength="255" /></el-form-item>
        </div>
        <h5>费用与支付</h5>
        <div class="row">
          <el-form-item label="费用" prop="fee"><el-input-number v-model="form.fee" :min="0" :precision="2" :step="10" controls-position="right" placeholder="金额" /></el-form-item>
          <el-form-item label="币种" prop="currency"><el-select v-model="form.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" :label="c" /></el-select></el-form-item>
          <el-form-item label="计费周期" prop="billing_cycle"><el-radio-group v-model="form.billing_cycle"><el-radio-button value="月付">月付</el-radio-button><el-radio-button value="年付">年付</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="扣费日（每月）" prop="renewal_day"><el-input-number v-model="form.renewal_day" :min="1" :max="31" controls-position="right" placeholder="1-31" /></el-form-item>
          <el-form-item label="支付方式" prop="payment_method"><el-select v-model="form.payment_method" filterable allow-create default-first-option><el-option v-for="m in store.options.payment_methods" :key="m" :value="m" :label="m" /></el-select></el-form-item>
          <el-form-item label="付款人 / 卡片归属" prop="payer_name"><el-select v-model="form.payer_name" filterable allow-create clearable default-first-option placeholder="谁的卡在付"><el-option v-for="p in payerOptions" :key="p" :value="p" :label="p" /></el-select></el-form-item>
          <el-form-item label="开始订阅日期" prop="start_date"><el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" placeholder="选择日期" /></el-form-item>
        </div>
        <h5>使用情况</h5>
        <div class="row">
          <el-form-item label="使用人" prop="users"><el-input v-model="form.users" placeholder="多人用顿号分隔" maxlength="2000" /></el-form-item>
          <el-form-item label="用于项目" prop="projects"><el-input v-model="form.projects" placeholder="多个项目用顿号分隔" maxlength="2000" /></el-form-item>
        </div>
        <el-form-item label="备注" prop="notes"><el-input v-model="form.notes" type="textarea" :rows="3" maxlength="5000" placeholder="恢复码保存位置、账号注意事项等" /></el-form-item>
        <div v-if="planChanged" class="plan-change">
          <div class="pc-title">
            <template v-if="statusShift === 'pause'">⏸ 将停订：<b>{{ editing.plan_name }}</b> 停止使用</template>
            <template v-else-if="statusShift === 'resume'">⏵ 恢复订阅：<b>{{ planSummary(form) }}</b></template>
            <template v-else>⇄ 检测到套餐调整：<s>{{ planSummary(editing) }}</s> → <b>{{ planSummary(form) }}</b></template>
          </div>
          <p>保存后会记入「套餐变更」历史（停订期间的月份会显示为「停订」）。已录入的账单保留当时的套餐名称，不受影响。</p>
          <div class="row">
            <el-form-item label="生效日期"><el-date-picker v-model="form.change_effective_date" type="date" value-format="YYYY-MM-DD" placeholder="默认今天" /></el-form-item>
            <el-form-item label="调整原因"><el-input v-model="form.change_note" maxlength="500" placeholder="如 额度不够升级、项目结束降级" /></el-form-item>
          </div>
        </div>
      </AppForm>
      <template #footer>
        <div class="dlg-foot">
          <el-button v-if="editing" type="danger" plain :loading="deleting" @click="removeAccount">删除账号</el-button>
          <span class="grow"></span>
          <el-button @click="editorVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
        </div>
      </template>
    </DraggableFormDialog>

    <!-- 记账与历史 -->
    <AiBillDialog v-model="billVisible" :store="store" :account="billAccount" :month="month" />
    <AiAccountHistory v-model="historyVisible" :store="store" :account="historyAccount" :month="month" />
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AiBillDialog from './AiBillDialog.vue'
import AiAccountHistory from './AiAccountHistory.vue'
import { money, moneyList, providerColor, shiftMonth, signedAmount, sumByCurrency } from './aiUsage'

const props = defineProps({ store: { type: Object, required: true }, month: { type: String, required: true }, provider: { type: String, default: '' } })
defineEmits(['update:month'])
const store = props.store

const monthLabel = computed(() => `${Number(props.month.slice(5))} 月`)
const shortMonth = m => { const [y, mm] = m.split('-'); return mm === '01' ? `${y.slice(2)}年1月` : `${Number(mm)}月` }
const initials = name => (name || '?').split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const split = text => (text || '').split(/[、,，;；\n]+/).map(s => s.trim()).filter(Boolean)
const avatarColor = name => providerColor(name + '#')

// 筛选
const keyword = ref('')
const status = ref('使用中')
const byProvider = computed(() => store.accounts.value.filter(a => !props.provider || a.provider === props.provider))
const statusTabs = computed(() => [
  { value: '使用中', label: '使用中', count: byProvider.value.filter(a => a.status === '使用中').length },
  { value: '已停用', label: '已停用', count: byProvider.value.filter(a => a.status === '已停用').length },
  { value: 'all', label: '全部', count: byProvider.value.length }
])
const filtered = computed(() => {
  const words = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  return byProvider.value.filter(a => status.value === 'all' || a.status === status.value).filter(a => {
    const hay = [a.provider, a.plan_name, a.account, a.users, a.projects, a.payer_name, a.payment_method, a.login_method, a.notes].join(' ').toLowerCase()
    return words.every(w => hay.includes(w))
  })
})
const pendingVisible = computed(() => store.pending.value.filter(a => !props.provider || a.provider === props.provider))
const chargeState = a => store.billsOf(a.id).length ? 'done' : a.status === '使用中' ? 'todo' : 'idle'

// 月费趋势
const currencies = computed(() => {
  const set = new Set([...store.charges.value.map(c => c.currency), ...store.active.value.filter(a => a.monthly_fee != null).map(a => a.currency)])
  return set.size ? [...set] : ['USD']
})
const currencyPick = ref('')
const currency = computed({ get: () => currencies.value.includes(currencyPick.value) ? currencyPick.value : currencies.value[0], set: v => { currencyPick.value = v } })
const accountIds = computed(() => new Set(byProvider.value.map(a => a.id)))
const feeTrend = computed(() => Array.from({ length: 6 }, (_, i) => {
  const m = shiftMonth(props.month, i - 5)
  const list = store.charges.value.filter(c => c.month === m && c.currency === currency.value && accountIds.value.has(c.account_id))
  const actual = list.reduce((n, c) => n + signedAmount(c), 0)
  let expected = 0
  if (m === props.month) {
    expected = byProvider.value.filter(a => a.status === '使用中' && a.currency === currency.value && a.monthly_fee != null && !store.hasSubscriptionBill(a.id)).reduce((n, a) => n + a.monthly_fee, 0)
  }
  return { month: m, actual: Math.round(actual * 100) / 100, expected: Math.round(expected * 100) / 100 }
}))
const feePeak = computed(() => Math.max(0, ...feeTrend.value.map(p => p.actual + p.expected)))
const feeHeight = v => !v || !feePeak.value ? '0%' : Math.max(3, 100 * v / feePeak.value) + '%'

// 付款人
const payers = computed(() => {
  const map = new Map()
  for (const a of byProvider.value.filter(x => x.status === '使用中')) {
    const name = a.payer_name || '未登记'
    if (!map.has(name)) map.set(name, [])
    map.get(name).push(a)
  }
  return [...map].map(([name, list]) => ({ name, count: list.length, totals: sumByCurrency(list, a => a.monthly_fee), methods: [...new Set(list.map(a => a.payment_method))] }))
    .sort((a, b) => (b.totals[0]?.amount || 0) - (a.totals[0]?.amount || 0))
})
const payerOptions = computed(() => [...new Set(store.accounts.value.map(a => a.payer_name).filter(Boolean))])

// 密码
const shown = reactive({})
async function toggle(a) {
  if (shown[a.id]) { shown[a.id] = false; return }
  try { await store.reveal(a.id); shown[a.id] = true } catch (e) { ElMessage.error(e?.response?.data?.detail || '读取密码失败') }
}
async function copy(text, label) {
  try { await navigator.clipboard.writeText(text); ElMessage.success(`${label}已复制`) } catch { ElMessage.warning('复制失败，请手动选择') }
}
async function copyPassword(a) {
  try { await copy(await store.reveal(a.id), '密码') } catch (e) { ElMessage.error(e?.response?.data?.detail || '读取密码失败') }
}

// 编辑
const blank = () => ({ provider: props.provider || 'OpenAI', plan_name: '', account: '', password: '', login_method: '邮箱密码', verification: '', fee: null, currency: 'USD', billing_cycle: '月付', renewal_day: null, payment_method: '信用卡', payer_name: '', seats: 1, users: '', projects: '', start_date: null, status: '使用中', notes: '' })
const form = reactive({ ...blank(), change_effective_date: null, change_note: '' })
const editing = ref(null)
const editorVisible = ref(false)
const passwordLoaded = ref(true)
const saving = ref(false)
const deleting = ref(false)
const formRef = ref()
const rules = {
  provider: [{ required: true, message: '请选择服务商', trigger: 'change' }],
  plan_name: [{ required: true, message: '请填写套餐名称', trigger: 'blur' }],
  account: [{ required: true, message: '请填写登录账号', trigger: 'blur' }],
  login_method: [{ required: true, message: '请选择登录方式', trigger: 'change' }],
  payment_method: [{ required: true, message: '请选择支付方式', trigger: 'change' }]
}

async function openEditor(account) {
  editing.value = account || null
  Object.assign(form, blank(), account ? Object.fromEntries(Object.keys(blank()).map(k => [k, account[k] ?? blank()[k]])) : {})
  form.password = ''
  form.change_effective_date = null
  form.change_note = ''
  editorVisible.value = true
  formRef.value?.clearValidate?.()
  if (account?.has_password) {
    passwordLoaded.value = false
    try { form.password = await store.reveal(account.id) } catch { ElMessage.error('读取原密码失败，保存前请重新填写') } finally { passwordLoaded.value = true }
  }
}
async function submit() {
  try { await formRef.value.validate() } catch { return }
  if (editing.value && !passwordLoaded.value) return
  saving.value = true
  try {
    const payload = { ...form, ...(editing.value ? { revision: editing.value.revision } : {}) }
    if (!editing.value || !planChanged.value) { delete payload.change_effective_date; delete payload.change_note }
    await store.save(payload, editing.value?.id)
    editorVisible.value = false
    ElMessage.success('已保存')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
async function removeAccount() {
  const a = editing.value
  try { await ElMessageBox.confirm(`将删除「${a.plan_name}（${a.account}）」及其全部月费记录，不可恢复。`, '删除订阅账号', { type: 'warning', confirmButtonText: '删除' }) } catch { return }
  deleting.value = true
  try { await store.remove(a); editorVisible.value = false; ElMessage.success('已删除') } catch (e) { ElMessage.error(e?.response?.data?.detail || '删除失败') } finally { deleting.value = false }
}

// 记账与历史
const billVisible = ref(false)
const billAccount = ref(null)
function openBill(a) { billAccount.value = a; billVisible.value = true }
const historyVisible = ref(false)
const historyAccount = ref(null)
function openHistory(a) { historyAccount.value = a; historyVisible.value = true }
const planSummary = a => a ? `${a.plan_name} ${a.fee == null ? '' : money(a.fee, a.currency)}${a.billing_cycle === '年付' ? '/年' : '/月'}` : ''
const statusShift = computed(() => {
  const a = editing.value
  if (!a || a.status === form.status) return ''
  return form.status === '已停用' ? 'pause' : 'resume'
})
const planChanged = computed(() => {
  const a = editing.value
  return !!a && (!!statusShift.value || a.plan_name !== form.plan_name.trim() || (a.fee ?? null) !== (form.fee ?? null) || a.billing_cycle !== form.billing_cycle || a.currency !== form.currency)
})
const batching = ref(false)
async function recordAll() {
  const list = pendingVisible.value
  try { await ElMessageBox.confirm(`将为 ${list.length} 个使用中的账号按预估月费记入${monthLabel.value}（${moneyList(sumByCurrency(list, a => a.monthly_fee))}），已记账的不会覆盖。`, '按预估记账', { type: 'info' }) } catch { return }
  batching.value = true
  try { ElMessage.success(`已记账 ${await store.recordExpected(list.map(a => a.id))} 个账号`) } catch (e) { ElMessage.error(e?.response?.data?.detail || '记账失败') } finally { batching.value = false }
}

defineExpose({ openEditor })
</script>

<style scoped>
.acc { --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb; display: flex; flex-direction: column; gap: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }
button { font: inherit; cursor: pointer; }
h3, h4, h5, p { margin: 0; }
.acc-error { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-radius: 12px; background: #fef2f2; color: #b91c1c; font-size: 13px; }
.acc-error button { margin-left: auto; border: 0; background: #b91c1c; color: #fff; border-radius: 8px; padding: 4px 12px; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; } .span-3 { grid-column: 1 / -1; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.card-head h3 { font-size: 16px; font-weight: 650; }
.card-head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 40px 0; text-align: center; color: #94a3b8; font-size: 13px; background: repeating-linear-gradient(135deg, #fafbfd 0 10px, #f5f6fa 10px 20px); border-radius: 12px; }
.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button span { margin-left: 6px; font-size: 11px; color: #94a3b8; }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.search { width: 240px; }
.search :deep(.el-input__wrapper) { border-radius: 10px; }
.btn-dark, .btn-line { display: inline-flex; align-items: center; height: 36px; padding: 0 16px; border-radius: 10px; font-weight: 600; font-size: 13px; }
.btn-dark { border: 0; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); box-shadow: 0 6px 18px rgba(79,70,229,.3); }
.btn-line { border: 1px solid var(--line); color: var(--ink-2); background: #fff; }
.btn-line:hover:not(:disabled) { border-color: #a5b4fc; color: #4338ca; }
.btn-line:disabled { opacity: .5; cursor: not-allowed; }

.bars { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; height: 220px; }
.bar-col { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 10px 0 8px; border: 0; border-radius: 14px; background: transparent; }
.bar-col:hover { background: var(--bg); }
.bar-col.active { background: linear-gradient(180deg, #eef2ff, #f8fafc); }
.bar-value { font-size: 12px; font-weight: 600; color: var(--ink-2); white-space: nowrap; }
.bar-col.active .bar-value { color: #4f46e5; }
.bar-track { flex: 1; width: 100%; max-width: 56px; display: flex; align-items: flex-end; border-radius: 10px; background: repeating-linear-gradient(0deg, transparent 0 23px, #f1f3f8 23px 24px); }
.bar-stack { width: 100%; display: flex; flex-direction: column; border-radius: 10px 10px 4px 4px; overflow: hidden; transition: height .45s cubic-bezier(.2,.8,.2,1); }
.bar-act { background: linear-gradient(180deg, #10b981, #059669); flex-basis: 0; }
.bar-est { background: repeating-linear-gradient(135deg, #a7f3d0 0 6px, #d1fae5 6px 12px); flex-basis: 0; }
.bar-label { font-size: 12px; color: var(--mute); }
.bar-col.active .bar-label { color: var(--ink); font-weight: 600; }

.payers { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
.payers li { display: flex; gap: 12px; align-items: center; }
.avatar { flex: none; width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; color: #fff; font-size: 12px; font-weight: 700; }
.payer-body { flex: 1; min-width: 0; }
.payer-line { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.payer-line b { font-weight: 650; white-space: nowrap; }
.payer-body small { font-size: 12px; color: var(--mute); }

.acc-empty { text-align: center; padding: 40px 20px; }
.acc-empty h4 { font-size: 16px; }
.acc-empty p { margin: 8px auto 20px; max-width: 520px; color: var(--mute); font-size: 13px; }

.tiles { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); }
.tile { --c: #000; position: relative; display: flex; flex-direction: column; gap: 14px; min-width: 0; padding: 16px 16px 0; border-radius: 16px; border: 1px solid var(--line); background: #fff; overflow: hidden; transition: box-shadow .15s, border-color .15s; }
.tile::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--c); }
.tile:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--line)); box-shadow: 0 10px 24px rgba(15,23,42,.07); }
.tile.off { opacity: .7; }
.tile.off::before { background: #cbd5e1; }
.tile header { display: flex; align-items: center; gap: 10px; }
.logo { flex: none; width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.tile-name { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.tile-name strong { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-name small { font-size: 12px; color: var(--mute); }
.tag { flex: none; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag-on { color: #047857; background: #ecfdf5; } .tag-off { color: #64748b; background: #f1f5f9; }
.icon-btn { flex: none; width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--mute); }
.icon-btn:hover { color: #4f46e5; border-color: #a5b4fc; }

.cred { margin: 0; padding: 12px; border-radius: 12px; background: var(--bg); display: flex; flex-direction: column; gap: 8px; }
.cred > div { display: grid; grid-template-columns: 36px 1fr; align-items: center; gap: 8px; }
.cred dt { font-size: 12px; color: var(--mute); }
.cred dd { margin: 0; display: flex; align-items: center; gap: 6px; min-width: 0; flex-wrap: wrap; }
.mono { font: 13px/1.4 ui-monospace, SFMono-Regular, Consolas, monospace; color: var(--ink); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; user-select: text; }
.mini { border: 0; padding: 2px 8px; border-radius: 6px; background: #fff; color: #4f46e5; font-size: 12px; box-shadow: 0 0 0 1px var(--line); }
.mini:hover { background: #eef2ff; }
.mini.strong { background: #4f46e5; color: #fff; box-shadow: none; }
.pill { padding: 2px 8px; border-radius: 999px; font-size: 12px; background: #fff; color: var(--ink-2); box-shadow: 0 0 0 1px var(--line); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.pill-2fa { color: #7c3aed; background: #f5f3ff; box-shadow: none; }

.fee { display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.fee b { font-size: 22px; font-weight: 700; letter-spacing: -.01em; }
.fee span { margin-left: 4px; font-size: 12px; color: var(--mute); }
.fee small { display: block; font-size: 12px; color: var(--mute); }
.pay { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; font-size: 12px; }
.payer { padding: 2px 8px; border-radius: 999px; background: #fff7ed; color: #c2410c; font-size: 12px; }
.muted { font-size: 12px; color: var(--mute); }
.tile-foot { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.proj { padding: 2px 8px; border-radius: 999px; font-size: 11px; color: var(--ink-2); background: var(--bg); }

.charge { margin: 0 -16px; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; border-top: 1px solid var(--line); flex-wrap: wrap; }
.charge-actions { display: inline-flex; gap: 6px; margin-left: auto; }
.unpaid { margin-left: 6px; font-style: normal; padding: 1px 6px; border-radius: 4px; background: #fef3c7; color: #b45309; }
.plan-change { margin-top: 4px; padding: 14px 16px 2px; border-radius: 12px; background: #f5f3ff; border: 1px dashed #c4b5fd; }
.pc-title { font-size: 13px; color: #5b21b6; }
.pc-title s { color: #94a3b8; }
.plan-change p { margin: 6px 0 10px; font-size: 12px; color: #6b7280; }
.charge.done { background: #f0fdf4; color: #047857; }
.charge.todo { background: #fffbeb; color: #b45309; }
.charge.idle { background: #f8fafc; color: var(--mute); }

.acc-form h5 { margin: 6px 0 10px; padding-left: 8px; border-left: 3px solid #6366f1; font-size: 13px; color: var(--ink-2); }
.row { display: grid; gap: 0 16px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.row.two { grid-template-columns: 1fr 120px; }
.row :deep(.el-select), .row :deep(.el-input-number), .row :deep(.el-date-editor) { width: 100%; }
.dlg-foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
.charge-head { display: flex; flex-direction: column; gap: 2px; margin-bottom: 12px; padding: 10px 12px; border-radius: 10px; background: #f6f7fb; }
.charge-head span { font-size: 12px; color: #64748b; }

@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
@media (max-width: 640px) { .row { grid-template-columns: minmax(0, 1fr); } .search { width: 100%; } .tiles { grid-template-columns: minmax(0, 1fr); } }
</style>

<style>
.ai-account-dialog.el-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.ai-account-dialog > .el-dialog__header, .ai-account-dialog > .el-dialog__footer { flex-shrink: 0; }
.ai-account-dialog > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.ai-account-dialog > .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: #fafbfd; }
</style>
