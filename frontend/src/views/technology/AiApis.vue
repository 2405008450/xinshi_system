<template>
  <div class="apis">
    <div v-if="store.error.value" class="err"><span>{{ store.error.value }}</span><button type="button" @click="store.load()">重试</button></div>

    <div v-if="hasApiFocus" class="focus-bar" role="region" aria-label="当前聚焦筛选">
      <span class="focus-tag">已聚焦</span>
      <button v-if="focusedEndpoint" type="button" class="focus-pill" @click="toggleApiFocus('endpoint', focusedEndpoint.id)">
        <em>API 接口</em><b>{{ focusedEndpoint.name }}（{{ focusedEndpoint.provider }}）</b><i aria-hidden="true">×</i>
      </button>
      <button v-if="apiFocus.project" type="button" class="focus-pill" @click="toggleApiFocus('project', apiFocus.project)">
        <em>项目</em><b>{{ apiFocus.project }}</b><i aria-hidden="true">×</i>
      </button>
      <button type="button" class="focus-clear" @click="clearApiFocus">恢复全部视角 <em>Esc</em></button>
    </div>

    <section v-if="hasApiFocus" class="focus-summary">
      <div class="fs-item">
        <span>全期累计费用</span>
        <strong :title="moneyList(focusApiStats.cost)">{{ focusApiStats.cost.length ? showMoney(focusApiStats.cost) : '—' }}</strong>
      </div>
      <div class="fs-item">
        <span>全期累计 Token</span>
        <strong>{{ compact(focusApiStats.tokens) }}</strong>
      </div>
      <div class="fs-item">
        <span>活跃月份</span>
        <strong>{{ focusApiStats.monthCount }} 个月</strong>
        <small v-if="focusApiStats.range">{{ focusApiStats.range }}</small>
      </div>
      <div class="fs-item">
        <span>累计请求</span>
        <strong>{{ compact(focusApiStats.requests) }}</strong>
        <small>{{ focusApiStats.records }} 条月度记录</small>
      </div>
    </section>

    <div class="grid">
      <!-- 费用趋势 -->
      <section class="card span-2">
        <header class="card-head">
          <div>
            <h3>近六个月 API 费用<span v-if="hasApiFocus" class="title-focus"> · {{ focusApiTitle }}</span></h3>
            <p>按接口堆叠；点击柱形切换月份，点击下方接口卡片或右侧项目可单独聚焦</p>
          </div>
          <div v-if="!displayCurrency && currencies.length > 1" class="seg"><button v-for="c in currencies" :key="c" type="button" :class="{ on: currency === c }" @click="currency = c">{{ c }}</button></div>
        </header>
        <div class="bars">
          <button v-for="p in trend" :key="p.month" type="button" class="bar-col" :class="{ active: p.month === month, future: p.month > maxMonth }" :title="p.parts.map(x => `${x.name}：${money(x.cost, currency)}`).join('\n')" @click="p.month <= maxMonth && $emit('update:month', p.month)">
            <span class="bar-value">{{ p.total ? money(p.total, currency) : '—' }}</span>
            <span class="bar-track"><span class="bar-stack" :style="{ height: barHeight(p.total) }"><i v-for="x in p.parts" :key="x.id" :style="{ flexGrow: x.cost, background: providerColor(x.provider) }"></i></span></span>
            <span class="bar-label">{{ shortMonth(p.month) }}</span>
          </button>
        </div>
        <p v-if="!store.usage.value.length && store.loaded.value" class="hint">还没有用量记录。在下方接口卡片上点「导入账单」或「录入本月」。</p>
      </section>

      <!-- 项目费用排行 -->
      <section class="card">
        <header class="card-head"><div><h3>{{ monthLabel }} 项目费用</h3><p>点击项目可单独聚焦 · 按接口用量中的「项目」汇总</p></div></header>
        <ol v-if="projectRank.length" class="rank">
          <li
            v-for="(g, i) in projectRank"
            :key="g.name"
            class="clickable-row"
            :class="{ focused: apiFocus.project === g.name, dimmed: apiFocus.project && apiFocus.project !== g.name }"
            @click="toggleApiFocus('project', g.name)"
          >
            <span class="no" :class="'r' + (i + 1)">{{ i + 1 }}</span>
            <div class="rb">
              <div class="rl"><strong>{{ g.name }}</strong><b>{{ showMoney(g.cost) }}</b></div>
              <div class="rbar"><i :style="{ width: share(rankAmount(g.cost), rankAmount(projectRank[0].cost)) }"></i></div>
              <small>{{ g.endpoints }} 个接口 · Token {{ compact(g.tokens) }}{{ g.requests != null ? ` · 请求 ${compact(g.requests)}` : '' }}</small>
            </div>
          </li>
        </ol>
        <div v-else class="mini-empty">本月暂无用量记录</div>
      </section>

      <!-- 接口列表 -->
      <section class="card span-3">
        <header class="card-head">
          <div><h3>API 接口</h3><p>共 {{ filtered.length }} 个 · 点击卡片可单独聚焦各月费用与累计，再点恢复</p></div>
          <div class="tools">
            <el-input v-model="keyword" clearable placeholder="搜索接口、账号、项目" class="search" />
            <div class="seg"><button v-for="s in statusTabs" :key="s.value" type="button" :class="{ on: status === s.value }" @click="status = s.value">{{ s.label }}<span>{{ s.count }}</span></button></div>
          </div>
        </header>

        <div v-if="store.loading.value && !store.loaded.value" class="mini-empty">正在读取…</div>
        <div v-else-if="!store.endpoints.value.length" class="empty">
          <h4>还没有登记 API 接口</h4>
          <p>把 OpenRouter 的 Key、Vertex AI 的 GCP 项目、各家官方 API 或中转站分别登记为接口，之后每月导入一次账单即可统计费用和 Token。</p>
          <button type="button" class="btn-dark" @click="openEditor()">登记第一个接口</button>
        </div>
        <div v-else-if="!filtered.length" class="mini-empty">没有符合条件的接口</div>
        <div v-else class="tiles">
          <article
            v-for="e in filtered"
            :key="e.id"
            class="tile clickable-card"
            :class="{ off: e.status !== '使用中', focused: apiFocus.endpoint === e.id, dimmed: apiFocus.endpoint && apiFocus.endpoint !== e.id }"
            :style="{ '--c': providerColor(e.provider) }"
            @click="toggleApiFocus('endpoint', e.id)"
          >
            <header>
              <span class="logo">{{ initials(e.provider) }}</span>
              <div class="name"><strong :title="e.name">{{ e.name }}</strong><small>{{ e.provider }}</small></div>
              <span v-if="apiFocus.endpoint === e.id" class="tag tag-focus">已聚焦</span>
              <span v-else class="tag" :class="isOfficial(e.channel) ? 'official' : 'relay'">{{ isOfficial(e.channel) ? '官方' : e.channel }}</span>
              <button v-if="!e.sourceEndpoint" type="button" class="icon" title="编辑" @click.stop="openEditor(e)">✎</button>
            </header>
            <dl class="meta">
              <div v-if="e.account"><dt>账号/项目</dt><dd class="mono" :title="e.account">{{ e.account }}</dd></div>
              <div v-if="e.key_hint"><dt>Key</dt><dd class="mono">{{ e.key_hint }}</dd></div>
              <div v-if="e.sourceEndpoint"><dt>来源</dt><dd>OpenRouter · {{ e.billing_mode }}</dd></div>
              <div v-else><dt>计费</dt><dd>{{ e.billing_mode }} · {{ e.payment_method }}{{ e.payer_name ? ` · ${e.payer_name}` : '' }}</dd></div>
            </dl>
            <div class="nums">
              <div><span>本月费用</span><b>{{ knownZero(e) ? showMoney([{ currency: 'USD', amount: 0 }]) : showMoney(sumByCurrency(cardRows(e.id, month), u => u.cost)) }}</b></div>
              <div v-if="e.sourceEndpoint"><span>模型数</span><b>{{ modelCount(e) }}</b></div>
              <div v-else><span>Token</span><b>{{ compact(store.tokens(cardRows(e.id, month))) }}</b></div>
              <div><span>请求</span><b>{{ knownZero(e) ? 0 : e.sourceEndpoint ? requestsOf(e.id)?.toLocaleString('en-US') ?? '—' : compact(requestsOf(e.id)) }}</b></div>
            </div>
            <div v-if="e.billing_mode === '预充值'" class="balance" :class="balanceLevel(e)">
              <span>余额</span><b>{{ e.balance?.length ? showMoney(e.balance) : '未登记充值' }}</b>
              <small v-if="e.total_funded?.length">累计充值 {{ showMoney(e.total_funded) }}</small>
            </div>
            <div class="chips">
              <span v-for="p in projectsOf(e)" :key="p" class="proj">{{ p }}</span>
              <span class="muted">{{ e.last_month ? `最近记录 ${e.last_month}` : '尚无用量记录' }}</span>
            </div>
            <footer v-if="e.sourceEndpoint">
              <span class="muted">{{ knownZero(e) ? '本月无调用' : '按 BYOK 模型统计' }}</span>
            </footer>
            <footer v-else @click.stop>
              <button type="button" class="mini strong" @click.stop="openImport(e)">导入账单</button>
              <button type="button" class="mini" @click.stop="openMonth(e)">录入本月</button>
              <button v-if="e.billing_mode === '预充值'" type="button" class="mini" @click.stop="openTopups(e)">充值</button>
            </footer>
          </article>
        </div>
        <div v-for="source in sharedSources" :key="source.id" class="shared-actions">
          <span>OpenRouter BYOK 原始账单 · 录入和导入影响全部供应商</span>
          <button type="button" class="mini" @click="openEditor(source)">编辑原接口</button>
          <button type="button" class="mini" @click="openImport(source)">导入账单</button>
          <button type="button" class="mini" @click="openMonth(source)">录入本月</button>
        </div>
      </section>
    </div>

    <!-- 接口编辑 -->
    <DraggableFormDialog v-model="editorVisible" :title="editing ? '编辑 API 接口' : '登记 API 接口'" width="min(820px, calc(100vw - 32px))" top="6vh" class="ai-api-editor" append-to-body :close-on-click-modal="false" help-scope="none">
      <AppForm ref="formRef" :model="form" :rules="rules" label-position="top">
        <div class="row">
          <el-form-item label="服务商 / 平台" prop="provider"><el-select v-model="form.provider" filterable allow-create default-first-option><el-option v-for="p in store.options.providers" :key="p" :value="p" /></el-select></el-form-item>
          <el-form-item label="接口名称" prop="name"><el-input v-model="form.name" maxlength="100" placeholder="如 OpenRouter 翻译主 Key、Vertex 生产项目" /></el-form-item>
          <el-form-item label="渠道" prop="channel"><el-select v-model="form.channel" filterable allow-create default-first-option><el-option value="官方" /><el-option v-for="c in relayOptions" :key="c" :value="c" /></el-select></el-form-item>
          <el-form-item label="登录账号 / GCP 项目 ID" prop="account"><el-input v-model="form.account" maxlength="255" placeholder="如 tech@… 或 xinshi-ai-prod" /></el-form-item>
          <el-form-item label="Key 名称或后 4 位" prop="key_hint"><el-input v-model="form.key_hint" maxlength="100" placeholder="如 translate-main / …a1b2（不要填完整 Key）" /></el-form-item>
          <el-form-item label="计费方式" prop="billing_mode"><el-radio-group v-model="form.billing_mode"><el-radio-button value="后付费">后付费（按月账单）</el-radio-button><el-radio-button value="预充值">预充值（扣余额）</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="默认币种" prop="currency"><el-select v-model="form.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" /></el-select></el-form-item>
          <el-form-item label="支付方式" prop="payment_method"><el-select v-model="form.payment_method" filterable allow-create default-first-option><el-option v-for="m in ['信用卡', '借记卡', 'PayPal', '对公转账', 'GCP 结算账号', '加密货币', '其他']" :key="m" :value="m" /></el-select></el-form-item>
          <el-form-item label="付款人 / 卡片归属" prop="payer_name"><el-input v-model="form.payer_name" maxlength="100" /></el-form-item>
          <el-form-item label="状态" prop="status"><el-radio-group v-model="form.status"><el-radio-button value="使用中">使用中</el-radio-button><el-radio-button value="已停用">已停用</el-radio-button></el-radio-group></el-form-item>
          <el-form-item label="开始使用日期" prop="start_date"><el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="停用日期" prop="end_date"><el-date-picker v-model="form.end_date" type="date" value-format="YYYY-MM-DD" placeholder="仍在使用则留空" /></el-form-item>
        </div>
        <el-form-item label="调用该接口的项目" prop="projects"><el-input v-model="form.projects" maxlength="2000" placeholder="多个项目用顿号分隔，录入用量时可直接选择" /></el-form-item>
        <el-form-item label="备注" prop="notes"><el-input v-model="form.notes" type="textarea" :rows="3" maxlength="5000" placeholder="Base URL、限额、负责人、Key 存放位置等" /></el-form-item>
      </AppForm>
      <template #footer>
        <div class="dlg-foot">
          <el-button v-if="editing" type="danger" plain :loading="deleting" @click="removeEndpoint">删除接口</el-button>
          <span class="grow"></span>
          <el-button @click="editorVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
        </div>
      </template>
    </DraggableFormDialog>

    <!-- 充值记录 -->
    <DraggableFormDialog v-model="topupVisible" :title="`充值与赠金 · ${topupEndpoint?.name || ''}`" width="min(640px, calc(100vw - 32px))" append-to-body help-scope="none">
      <div v-if="topupEndpoint" class="bal-line">当前余额 <b>{{ topupEndpoint.balance?.length ? moneyList(topupEndpoint.balance) : '—' }}</b><span>= 充值 + 赠金 − 退款 − 已登记用量费用</span></div>
      <AppForm ref="topupRef" :model="topupForm" :rules="topupRules" label-position="top" class="topup-form">
        <div class="row four">
          <el-form-item label="日期" prop="topup_date"><el-date-picker v-model="topupForm.topup_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="类型" prop="kind"><el-select v-model="topupForm.kind"><el-option v-for="k in ['充值', '赠金', '退款']" :key="k" :value="k" /></el-select></el-form-item>
          <el-form-item label="金额" prop="amount"><el-input-number v-model="topupForm.amount" :min="0" :precision="2" controls-position="right" /></el-form-item>
          <el-form-item label="币种" prop="currency"><el-select v-model="topupForm.currency"><el-option v-for="c in store.options.currencies" :key="c" :value="c" /></el-select></el-form-item>
          <el-form-item label="赠金到期日" prop="expires_on"><el-date-picker v-model="topupForm.expires_on" type="date" value-format="YYYY-MM-DD" placeholder="可不填" /></el-form-item>
          <el-form-item label="备注" prop="note" class="wide"><el-input v-model="topupForm.note" maxlength="255" /></el-form-item>
        </div>
        <div class="tf-foot"><el-button type="primary" :loading="saving" @click="submitTopup">添加记录</el-button></div>
      </AppForm>
      <ul v-if="topups.length" class="topups">
        <li v-for="t in topups" :key="t.id">
          <span class="tag" :class="t.kind === '退款' ? 'relay' : 'official'">{{ t.kind }}</span>
          <b>{{ t.kind === '退款' ? '-' : '' }}{{ money(t.amount, t.currency) }}</b>
          <span>{{ t.topup_date }}{{ t.expires_on ? ` · 到期 ${t.expires_on}` : '' }}{{ t.note ? ` · ${t.note}` : '' }}</span>
          <el-button link type="danger" size="small" @click="removeTopup(t)">删除</el-button>
        </li>
      </ul>
      <div v-else class="mini-empty">还没有充值记录</div>
    </DraggableFormDialog>

    <AiApiImport v-model="importVisible" :store="store" :endpoint="activeEndpoint" :month="month" />
    <AiApiUsageDialog v-model="monthVisible" :store="store" :endpoint="activeEndpoint" :month="month" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppForm from '@/components/common/AppForm.vue'
import DraggableFormDialog from '@/components/common/DraggableFormDialog.vue'
import AiApiImport from './AiApiImport.vue'
import AiApiUsageDialog from './AiApiUsageDialog.vue'
import { DEFAULT_FX_RATES, compact, convertAmount, convertedMoneyList, isOfficial, money, moneyList, providerColor, shiftMonth, sumByCurrency } from './aiUsage'

const props = defineProps({
  store: { type: Object, required: true },
  month: { type: String, required: true },
  maxMonth: { type: String, required: true },
  provider: { type: String, default: '' },
  displayCurrency: { type: String, default: '' },
  fxRates: { type: Object, default: () => DEFAULT_FX_RATES }
})
defineEmits(['update:month'])
const store = props.store

const monthLabel = computed(() => `${Number(props.month.slice(5))} 月`)
const shortMonth = m => { const [y, mm] = m.split('-'); return mm === '01' ? `${y.slice(2)}年1月` : `${Number(mm)}月` }
const initials = name => (name || '?').split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const split = t => (t || '').split(/[、,，;；\n]+/).map(s => s.trim()).filter(Boolean)
const share = (v, base) => base ? Math.max(2, 100 * (v || 0) / base) + '%' : '0%'

const byProvider = computed(() => store.cards.value.filter(e => !props.provider || e.provider === props.provider))
const visibleIds = computed(() => new Set(byProvider.value.map(e => e.id)))

// 联动聚焦：点击接口卡片或项目排行可单独查看其趋势与累计，再点或按 Esc 恢复。
const apiFocus = reactive({ endpoint: '', project: '' })
const focusedEndpoint = computed(() => apiFocus.endpoint ? byProvider.value.find(e => e.id === apiFocus.endpoint) || null : null)
const hasApiFocus = computed(() => Boolean(focusedEndpoint.value || apiFocus.project))
const focusApiTitle = computed(() => [focusedEndpoint.value?.name, apiFocus.project].filter(Boolean).join(' · '))
function toggleApiFocus(key, val) { apiFocus[key] = apiFocus[key] === val ? '' : val }
function clearApiFocus() { apiFocus.endpoint = ''; apiFocus.project = '' }
function onApiKeydown(e) { if (e.key === 'Escape' && hasApiFocus.value) clearApiFocus() }
onMounted(() => window.addEventListener('keydown', onApiKeydown))
onUnmounted(() => window.removeEventListener('keydown', onApiKeydown))
watch(() => props.provider, () => {
  if (apiFocus.endpoint && !byProvider.value.some(e => e.id === apiFocus.endpoint)) apiFocus.endpoint = ''
})

const scopedCards = computed(() => focusedEndpoint.value ? [focusedEndpoint.value] : byProvider.value)
const focusedUsageAll = computed(() => store.cardUsage.value.filter(u => {
  if (!visibleIds.value.has(u.endpoint_id)) return false
  if (apiFocus.endpoint && u.endpoint_id !== apiFocus.endpoint) return false
  if (apiFocus.project && (u.project || '未分配') !== apiFocus.project) return false
  return true
}))
const focusApiStats = computed(() => {
  const list = focusedUsageAll.value
  const months = [...new Set(list.map(u => u.month))].sort()
  const reqRows = list.filter(u => u.requests != null)
  return {
    cost: sumByCurrency(list, u => u.cost),
    tokens: store.tokens(list),
    monthCount: months.length,
    range: months.length ? `${months[0]} ~ ${months.at(-1)}` : '',
    requests: reqRows.length ? reqRows.reduce((n, u) => n + (u.requests || 0), 0) : null,
    records: list.length
  }
})
const keyword = ref('')
const status = ref('使用中')
const statusTabs = computed(() => [
  { value: '使用中', label: '使用中', count: byProvider.value.filter(e => e.status === '使用中').length },
  { value: '已停用', label: '已停用', count: byProvider.value.filter(e => e.status === '已停用').length },
  { value: 'all', label: '全部', count: byProvider.value.length }
])
const filtered = computed(() => {
  const words = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  return byProvider.value.filter(e => status.value === 'all' || e.status === status.value).filter(e => {
    const hay = [e.provider, e.name, e.channel, e.account, e.key_hint, e.projects, e.payer_name, e.notes].join(' ').toLowerCase()
    return words.every(w => hay.includes(w))
  })
})
const cardRows = (id, month) => store.cardUsage.value.filter(r => r.endpoint_id === id && r.month === month)
const knownZero = e => e.coveredMonths?.has(props.month) && !cardRows(e.id, props.month).length
const modelCount = e => e.coveredMonths.has(props.month) ? new Set(cardRows(e.id, props.month).map(r => r.model)).size : '—'
const sharedSources = computed(() => [...new Set(filtered.value.map(e => e.sourceEndpoint).filter(Boolean))])
const requestsOf = id => { const list = cardRows(id, props.month).filter(u => u.requests != null); return list.length ? list.reduce((n, u) => n + u.requests, 0) : null }
const projectsOf = e => { if (e.sourceEndpoint) return split(e.projects); const used = [...new Set(cardRows(e.id, props.month).map(u => u.project).filter(Boolean))]; return (used.length ? used : split(e.projects)).slice(0, 6) }
const balanceLevel = e => {
  const bal = e.balance?.[0]?.amount, funded = e.total_funded?.[0]?.amount
  if (bal == null) return 'none'
  if (bal < 0) return 'neg'
  return funded && bal < funded * 0.15 ? 'low' : 'ok'
}
const relayOptions = computed(() => [...new Set(store.endpoints.value.map(e => e.channel).filter(c => c && !isOfficial(c)))])

// 趋势
const showMoney = list => convertedMoneyList(list, props.displayCurrency, props.fxRates)
const rankAmount = list => (list || []).reduce((n, item) => n + convertAmount(item.amount, item.currency, props.displayCurrency || list[0]?.currency, props.fxRates), 0)
const currencies = computed(() => { const s = new Set(store.usage.value.map(u => u.currency)); return s.size ? [...s] : ['USD'] })
const currencyPick = ref('')
const currency = computed({
  get: () => props.displayCurrency || (currencies.value.includes(currencyPick.value) ? currencyPick.value : currencies.value[0]),
  set: v => { currencyPick.value = v }
})
const trend = computed(() => {
  const convertAll = !!props.displayCurrency
  return Array.from({ length: 6 }, (_, i) => {
    const m = shiftMonth(props.month, i - 5)
    const parts = scopedCards.value.map(e => ({
      id: e.id, name: e.name, provider: e.provider,
      cost: cardRows(e.id, m)
        .filter(u => (!apiFocus.project || (u.project || '未分配') === apiFocus.project) && (convertAll || u.currency === currency.value))
        .reduce((n, u) => n + convertAmount(u.cost || 0, u.currency, currency.value, props.fxRates), 0)
    })).filter(x => x.cost > 0)
    return { month: m, parts, total: Math.round(parts.reduce((n, x) => n + x.cost, 0) * 100) / 100 }
  })
})
const peak = computed(() => Math.max(0, ...trend.value.map(p => p.total)))
const barHeight = v => !v || !peak.value ? '0%' : Math.max(3, 100 * v / peak.value) + '%'

const projectRank = computed(() => {
  const map = new Map()
  for (const u of store.cardUsage.value.filter(x => x.month === props.month && visibleIds.value.has(x.endpoint_id) && (!apiFocus.endpoint || x.endpoint_id === apiFocus.endpoint))) {
    const name = u.project || '未分配'
    if (!map.has(name)) map.set(name, [])
    map.get(name).push(u)
  }
  return [...map].map(([name, list]) => ({
    name, cost: sumByCurrency(list, u => u.cost), tokens: store.tokens(list), endpoints: new Set(list.map(u => u.endpoint_id)).size,
    requests: list.some(u => u.requests != null) ? list.reduce((n, u) => n + (u.requests || 0), 0) : null
  })).sort((a, b) => rankAmount(b.cost) - rankAmount(a.cost))
})

// 导入与录入
const activeEndpoint = ref(null)
const importVisible = ref(false)
const monthVisible = ref(false)
function openImport(e) { activeEndpoint.value = e; importVisible.value = true }
function openMonth(e) { activeEndpoint.value = e; monthVisible.value = true }

// 编辑
const blank = () => ({ provider: props.provider || 'OpenRouter', name: '', channel: '官方', account: '', key_hint: '', billing_mode: '后付费', currency: 'USD', payment_method: '信用卡', payer_name: '', projects: '', start_date: null, end_date: null, status: '使用中', notes: '' })
const form = reactive(blank())
const editing = ref(null)
const editorVisible = ref(false)
const saving = ref(false)
const deleting = ref(false)
const formRef = ref()
const rules = {
  provider: [{ required: true, message: '请选择服务商', trigger: 'change' }],
  name: [{ required: true, message: '请填写接口名称', trigger: 'blur' }],
  channel: [{ required: true, message: '请填写渠道', trigger: 'change' }]
}
function openEditor(e) {
  editing.value = e || null
  Object.assign(form, blank(), e ? Object.fromEntries(Object.keys(blank()).map(k => [k, e[k] ?? blank()[k]])) : {})
  if (!e && form.provider === 'OpenRouter') form.billing_mode = '预充值'
  editorVisible.value = true
  formRef.value?.clearValidate?.()
}
async function submit() {
  try { await formRef.value.validate() } catch { return }
  saving.value = true
  try {
    await store.save({ ...form, ...(editing.value ? { revision: editing.value.revision } : {}) }, editing.value?.id)
    editorVisible.value = false
    ElMessage.success('已保存')
  } catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
async function removeEndpoint() {
  const e = editing.value
  try { await ElMessageBox.confirm(`将删除「${e.name}」及其全部用量和充值记录，不可恢复。`, '删除接口', { type: 'warning', confirmButtonText: '删除' }) } catch { return }
  deleting.value = true
  try { await store.remove(e); editorVisible.value = false; ElMessage.success('已删除') } catch (err) { ElMessage.error(err?.response?.data?.detail || '删除失败') } finally { deleting.value = false }
}

// 充值
const topupVisible = ref(false)
const topupEndpointId = ref(null)
const topupEndpoint = computed(() => store.endpoints.value.find(e => e.id === topupEndpointId.value))
const topups = ref([])
const topupRef = ref()
const topupForm = reactive({})
const topupRules = { topup_date: [{ required: true, message: '请选择日期', trigger: 'change' }], amount: [{ required: true, message: '请填写金额', trigger: 'change' }] }
async function loadTopups() { topups.value = (await store.topups(topupEndpointId.value)).items }
async function openTopups(e) {
  topupEndpointId.value = e.id
  Object.assign(topupForm, { topup_date: new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10), kind: '充值', amount: null, currency: e.currency, expires_on: null, note: '' })
  topups.value = []
  topupVisible.value = true
  try { await loadTopups() } catch { ElMessage.error('读取充值记录失败') }
}
async function submitTopup() {
  try { await topupRef.value.validate() } catch { return }
  saving.value = true
  try { await store.addTopup(topupEndpointId.value, { ...topupForm }); topupForm.amount = null; topupForm.note = ''; await loadTopups(); ElMessage.success('已添加') }
  catch (e) { ElMessage.error(e?.response?.data?.detail?.toString?.() || '保存失败') } finally { saving.value = false }
}
async function removeTopup(t) {
  try { await ElMessageBox.confirm(`删除 ${t.topup_date} 的${t.kind}记录？`, '删除', { type: 'warning' }) } catch { return }
  try { await store.removeTopup(t.id); await loadTopups() } catch { ElMessage.error('删除失败') }
}

defineExpose({ openEditor })
</script>

<style scoped>
.apis { --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb; display: flex; flex-direction: column; gap: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }
button { font: inherit; cursor: pointer; }
h3, h4, p { margin: 0; }
.err { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-radius: 12px; background: #fef2f2; color: #b91c1c; font-size: 13px; }
.err button { margin-left: auto; border: 0; background: #b91c1c; color: #fff; border-radius: 8px; padding: 4px 12px; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; } .span-3 { grid-column: 1 / -1; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.card-head h3 { font-size: 16px; font-weight: 650; }
.card-head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 36px 0; text-align: center; color: #94a3b8; font-size: 13px; background: repeating-linear-gradient(135deg, #fafbfd 0 10px, #f5f6fa 10px 20px); border-radius: 12px; }
.hint { margin: 10px 0 0; padding: 8px 12px; border-radius: 10px; background: #f8fafc; font-size: 12px; color: var(--mute); }
.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button span { margin-left: 6px; font-size: 11px; color: #94a3b8; }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.search { width: 240px; }
.btn-dark { display: inline-flex; align-items: center; height: 36px; padding: 0 16px; border-radius: 10px; font-weight: 600; font-size: 13px; border: 0; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); }

.bars { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; height: 220px; }
.bar-col { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 10px 0 8px; border: 0; border-radius: 14px; background: transparent; }
.bar-col:hover { background: var(--bg); }
.bar-col.active { background: linear-gradient(180deg, #eef2ff, #f8fafc); }
.bar-col.future { opacity: .4; cursor: default; }
.bar-value { font-size: 12px; font-weight: 600; color: var(--ink-2); white-space: nowrap; }
.bar-col.active .bar-value { color: #4f46e5; }
.bar-track { flex: 1; width: 100%; max-width: 56px; display: flex; align-items: flex-end; border-radius: 10px; background: repeating-linear-gradient(0deg, transparent 0 23px, #f1f3f8 23px 24px); }
.bar-stack { width: 100%; display: flex; flex-direction: column-reverse; gap: 2px; border-radius: 10px 10px 4px 4px; overflow: hidden; transition: height .45s cubic-bezier(.2,.8,.2,1); }
.bar-stack i { flex-basis: 0; min-height: 2px; }
.bar-label { font-size: 12px; color: var(--mute); }
.bar-col.active .bar-label { color: var(--ink); font-weight: 600; }

.rank { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 14px; }
.rank li { display: flex; gap: 12px; }
.no { flex: none; width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: var(--mute); background: var(--bg); }
.no.r1 { color: #fff; background: linear-gradient(135deg, #f59e0b, #f97316); } .no.r2 { color: #fff; background: linear-gradient(135deg, #94a3b8, #64748b); } .no.r3 { color: #fff; background: linear-gradient(135deg, #d97706, #92400e); }
.rb { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.rl { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.rl strong { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rbar { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.rbar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, #6366f1, #22d3ee); }
.rb small { font-size: 11px; color: var(--mute); }

.empty { text-align: center; padding: 40px 20px; }
.empty h4 { font-size: 16px; }
.empty p { margin: 8px auto 20px; max-width: 560px; color: var(--mute); font-size: 13px; }
.tiles { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); }
.tile { --c: #000; position: relative; display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 16px 16px 0; border-radius: 16px; border: 1px solid var(--line); background: #fff; overflow: hidden; transition: box-shadow .15s, border-color .15s; }
.tile::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--c); }
.tile:hover { border-color: color-mix(in srgb, var(--c) 40%, var(--line)); box-shadow: 0 10px 24px rgba(15,23,42,.07); }
.tile.off { opacity: .7; }
.tile header { display: flex; align-items: center; gap: 10px; }
.logo { flex: none; width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.name { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.name strong { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.name small { font-size: 12px; color: var(--mute); }
.tag { flex: none; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag.official { color: #047857; background: #ecfdf5; } .tag.relay { color: #b45309; background: #fffbeb; }
.icon { flex: none; width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--line); background: #fff; color: var(--mute); }
.icon:hover { color: #4f46e5; border-color: #a5b4fc; }
.meta { margin: 0; display: flex; flex-direction: column; gap: 4px; font-size: 12px; }
.meta > div { display: grid; grid-template-columns: 70px 1fr; gap: 8px; }
.meta dt { color: var(--mute); } .meta dd { margin: 0; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink-2); }
.mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
.nums { display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 8px; padding: 10px 12px; border-radius: 12px; background: var(--bg); }
.nums div { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.nums span { font-size: 11px; color: var(--mute); }
.nums b { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.balance { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; padding: 8px 12px; border-radius: 10px; font-size: 12px; }
.balance b { font-size: 15px; }
.balance small { margin-left: auto; color: var(--mute); }
.balance.ok { background: #f0fdf4; color: #047857; } .balance.low { background: #fffbeb; color: #b45309; } .balance.neg { background: #fef2f2; color: #b91c1c; } .balance.none { background: #f8fafc; color: var(--mute); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.proj { padding: 2px 8px; border-radius: 999px; font-size: 11px; color: var(--ink-2); background: var(--bg); }
.muted { font-size: 11px; color: #94a3b8; margin-left: auto; }
.shared-actions { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:14px; font-size:12px; color:var(--mute); }
.tile footer { margin: 0 -16px; padding: 10px 16px; display: flex; gap: 6px; justify-content: flex-end; border-top: 1px solid var(--line); background: #fafbfd; }
.mini { border: 0; padding: 3px 10px; border-radius: 6px; background: #fff; color: #4f46e5; font-size: 12px; box-shadow: 0 0 0 1px var(--line); }
.mini:hover { background: #eef2ff; }
.mini.strong { background: #4f46e5; color: #fff; box-shadow: none; }

.row { display: grid; gap: 0 16px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.row.four { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.row .wide { grid-column: span 3; }
.row :deep(.el-select), .row :deep(.el-input-number), .row :deep(.el-date-editor) { width: 100%; }
.dlg-foot { display: flex; align-items: center; gap: 8px; }
.grow { flex: 1; }
.bal-line { margin-bottom: 12px; padding: 10px 12px; border-radius: 10px; background: #f6f7fb; font-size: 13px; }
.bal-line span { margin-left: 8px; font-size: 12px; color: #64748b; }
.tf-foot { display: flex; justify-content: flex-end; margin-bottom: 12px; }
.topups { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.topups li { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 8px; background: #fafbfd; font-size: 13px; }
.topups li span:nth-child(3) { flex: 1; color: #64748b; font-size: 12px; }
.title-focus { color: #4f46e5; font-weight: 600; }
.focus-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px; border-radius: 14px; background: #eef2ff; border: 1px solid #c7d2fe; font-size: 13px; }
.focus-tag { font-size: 12px; font-weight: 700; color: #4338ca; padding: 2px 8px; border-radius: 6px; background: #e0e7ff; }
.focus-pill { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #a5b4fc; background: #fff; color: #1e1b4b; padding: 4px 10px; border-radius: 999px; font-size: 12px; transition: all .15s; }
.focus-pill:hover { border-color: #6366f1; background: #f5f3ff; }
.focus-pill em { font-style: normal; color: #64748b; }
.focus-pill b { font-weight: 600; }
.focus-pill i { font-style: normal; color: #94a3b8; font-size: 14px; line-height: 1; }
.focus-pill:hover i { color: #ef4444; }
.focus-clear { margin-left: auto; border: 1px solid #c7d2fe; background: #fff; color: #4338ca; padding: 4px 12px; border-radius: 8px; font-size: 12px; font-weight: 600; transition: all .15s; }
.focus-clear:hover { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.focus-clear em { font-style: normal; opacity: .65; margin-left: 4px; font-size: 11px; }
.focus-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; padding: 14px 18px; border-radius: 16px; background: linear-gradient(135deg, #f8fafc, #eef2ff); border: 1px solid #dbe4ff; }
.fs-item { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.fs-item span { font-size: 12px; color: var(--mute); }
.fs-item strong { font-size: 19px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fs-item small { font-size: 11px; color: #64748b; }
.clickable-card { cursor: pointer; }
.clickable-card.focused { border-color: var(--c); box-shadow: 0 0 0 2px color-mix(in srgb, var(--c) 25%, transparent), 0 10px 24px rgba(15,23,42,.08); }
.clickable-card.dimmed { opacity: .48; }
.clickable-card.dimmed:hover { opacity: .88; }
.tag-focus { color: #fff; background: #4f46e5; }
.rank li.clickable-row { cursor: pointer; padding: 6px 8px; margin: -6px -8px; border-radius: 10px; transition: background .15s, opacity .15s, box-shadow .15s; }
.rank li.clickable-row:hover { background: var(--bg); }
.rank li.clickable-row.focused { background: #eef2ff; box-shadow: inset 0 0 0 1px #c7d2fe; }
.rank li.clickable-row.dimmed { opacity: .45; }
.rank li.clickable-row.dimmed:hover { opacity: .85; }
@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
@media (max-width: 640px) { .row, .row.four { grid-template-columns: minmax(0, 1fr); } .row .wide { grid-column: auto; } .search { width: 100%; } .tiles { grid-template-columns: minmax(0, 1fr); } .focus-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>

<style>
.ai-api-editor.el-dialog { display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; }
.ai-api-editor > .el-dialog__header, .ai-api-editor > .el-dialog__footer { flex-shrink: 0; }
.ai-api-editor > .el-dialog__body { flex: 1; min-height: 0; overflow-y: auto; }
.ai-api-editor > .el-dialog__footer { border-top: 1px solid var(--el-border-color-lighter); background: #fafbfd; }
</style>
