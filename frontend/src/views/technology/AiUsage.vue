<template>
  <div class="ai-hub">
    <!-- 顶部总览 -->
    <section class="hero">
      <div class="hero-glow" aria-hidden="true"></div>
      <div class="hero-top">
        <div class="hero-title">
          <div class="views" role="tablist" aria-label="视图">
            <button type="button" role="tab" :aria-selected="view === 'usage'" :class="{ on: view === 'usage' }" @click="view = 'usage'"><i class="pulse"></i>用量分析</button>
            <button type="button" role="tab" :aria-selected="view === 'accounts'" :class="{ on: view === 'accounts' }" @click="view = 'accounts'">订阅账号与月费</button>
          </div>
          <h1>{{ view === 'usage' ? 'AI 订阅与 Token 用量' : 'AI 订阅账号与月费' }}</h1>
          <p v-if="view === 'usage'">汇总企业订阅套餐与 API 接口（官方及中转），按月追踪 Token 消耗与项目分摊。</p>
          <p v-else>登记每个订阅的登录账号、密码、验证方式、月费与付款人，按月记账统计订阅支出。</p>
        </div>
        <div class="hero-actions">
          <div class="stepper">
            <button type="button" aria-label="上个月" @click="month = shiftMonth(month, -1)">‹</button>
            <el-date-picker v-model="month" class="stepper-picker" type="month" value-format="YYYY-MM" format="YYYY 年 MM 月" :clearable="false" :editable="false" aria-label="统计月份" />
            <button type="button" aria-label="下个月" @click="month = shiftMonth(month, 1)">›</button>
          </div>
          <button v-if="view === 'accounts'" type="button" class="btn-light" @click="accountsRef?.openEditor()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
            新增账号
          </button>
          <button v-if="view === 'accounts'" type="button" class="btn-icon" aria-label="刷新" title="刷新" @click="accounts.loadAccounts()">↻</button>
          <button v-if="view === 'usage'" type="button" class="btn-light" @click="openImport">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0-4-4m4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" /></svg>
            导入月报
          </button>
          <el-dropdown v-if="view === 'usage'" trigger="click" @command="onCommand">
            <button type="button" class="btn-icon" aria-label="更多操作">⋯</button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="sample">加载示例数据</el-dropdown-item>
                <el-dropdown-item command="clear" :disabled="!rows.length">清空数据</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>

      <div v-if="view === 'accounts'" class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">{{ monthLabel }} · 已记账月费</span>
          <strong class="money" :title="moneyList(accounts.stats.value.actual)">{{ moneyList(accounts.stats.value.actual) }}</strong>
          <span class="kpi-sub">预估每月 {{ moneyList(accounts.stats.value.expected) }}</span>
        </div>
        <div class="kpi"><span class="kpi-label">使用中账号</span><strong>{{ accounts.loaded.value ? accounts.stats.value.active : '—' }}</strong><span class="kpi-sub">已停用 {{ accounts.stats.value.stopped }}</span></div>
        <div class="kpi"><span class="kpi-label">本月待记账</span><strong :class="{ warn: accounts.stats.value.pending }">{{ accounts.loaded.value ? accounts.stats.value.pending : '—' }}</strong><span class="kpi-sub">{{ accounts.stats.value.unpaid ? `另有 ${accounts.stats.value.unpaid} 笔账单未结` : '有月费但未登记订阅账单' }}</span></div>
        <div class="kpi"><span class="kpi-label">年付订阅</span><strong>{{ accounts.loaded.value ? accounts.stats.value.yearly : '—' }}</strong><span class="kpi-sub">月费按 12 个月折算</span></div>
        <div class="kpi"><span class="kpi-label">付款人</span><strong>{{ accounts.loaded.value ? accounts.stats.value.payers : '—' }}</strong><span class="kpi-sub">信用卡 / 账户归属人</span></div>
      </div>
      <div v-else class="kpis">
        <div class="kpi kpi-main">
          <span class="kpi-label">{{ monthLabel }} · 总 Token</span>
          <strong :title="exact(summary.total)">{{ compact(summary.total) }}</strong>
          <span v-if="delta != null" class="delta" :class="delta >= 0 ? 'up' : 'down'">
            {{ delta >= 0 ? '▲' : '▼' }} {{ Math.abs(delta).toFixed(1) }}% <em>较上月</em>
          </span>
          <span v-else class="kpi-sub">暂无上月对比</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">输入 / 输出</span>
          <strong class="pair"><span :title="exact(summary.input)">{{ compact(summary.input) }}</span><em>/</em><span :title="exact(summary.output)">{{ compact(summary.output) }}</span></strong>
          <div class="split" :class="{ off: inputShare == null }"><i :style="{ width: (inputShare ?? 0) + '%' }"></i></div>
          <span class="kpi-sub">{{ inputShare == null ? '仅有总量或暂无数据' : `输入 ${inputShare.toFixed(0)}% · 输出 ${(100 - inputShare).toFixed(0)}%` }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">订阅套餐</span>
          <strong>{{ hasMonth ? stats.sub : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth ? `${stats.subProviders} 家服务商` : '本月暂无记录' }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">API 接口</span>
          <strong>{{ hasMonth ? stats.api : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth ? `官方 ${stats.official} · 中转 ${stats.relay}` : '本月暂无记录' }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">覆盖项目</span>
          <strong>{{ hasMonth ? stats.projects : '—' }}</strong>
          <span class="kpi-sub">{{ hasMonth && topProject ? `最高：${topProject}` : '按项目分摊用量' }}</span>
        </div>
      </div>
    </section>

    <!-- 服务商筛选 -->
    <nav class="chips" aria-label="服务商筛选">
      <button type="button" class="chip" :class="{ on: !provider }" @click="provider = ''">
        全部服务商<b>{{ view === 'usage' ? compact(monthTotalAll) : accountChips.all || '' }}</b>
      </button>
      <button v-for="item in providerChips" :key="item.name" type="button" class="chip" :class="{ on: provider === item.name }" :style="{ '--c': providerColor(item.name) }" @click="provider = provider === item.name ? '' : item.name">
        <i class="dot"></i>{{ item.name }}
        <b v-if="view === 'usage' && item.total != null">{{ compact(item.total) }}</b>
        <b v-else-if="view === 'accounts' && accountChips[item.name]">{{ accountChips[item.name] }} 个</b>
      </button>
    </nav>

    <AiAccounts v-if="view === 'accounts'" ref="accountsRef" :store="accounts" :month="month" :provider="provider" @update:month="month = $event" />

    <template v-if="view === 'usage'">
    <div v-if="demo" class="banner demo">
      <span>正在查看<b>示例数据</b>，仅用于预览界面效果，不代表真实用量。</span>
      <button type="button" @click="clear">退出示例</button>
    </div>
    <div v-if="hasMonth && (summary.missing || partialSplit)" class="banner warn">
      <span v-if="summary.missing">有 {{ summary.missing }} 条记录未提供用量，统计仅包含已知 Token。</span>
      <span v-if="partialSplit">部分记录只有总量，输入 / 输出无法完整拆分。</span>
    </div>

    <!-- 完全没有数据：引导 -->
    <section v-if="!rows.length" class="onboard">
      <div class="onboard-art" aria-hidden="true">
        <span v-for="(p, i) in providers" :key="p" class="orb" :style="{ '--c': providerColor(p), '--i': i }">{{ initials(p) }}</span>
      </div>
      <h2>还没有用量数据</h2>
      <p>从 Excel 复制月度账单粘贴进来，即可生成趋势、服务商占比、资源清单和项目排行。</p>
      <ol class="steps">
        <li><b>1</b><span>按模板整理每月每个套餐 / 接口在各项目的用量</span></li>
        <li><b>2</b><span>点击「导入月报」粘贴表格内容</span></li>
        <li><b>3</b><span>切换月份、服务商查看分析结果</span></li>
      </ol>
      <div class="onboard-actions">
        <button type="button" class="btn-dark" @click="openImport">导入月报</button>
        <button type="button" class="btn-line" @click="loadSample">先看看示例</button>
      </div>
    </section>

    <template v-else>
      <div class="grid">
        <!-- 趋势 -->
        <section class="card span-2">
          <header class="card-head">
            <div><h3>近六个月 Token 趋势</h3><p>点击柱形切换月份{{ trend.some(p => p.missing) ? '，* 表示该月用量未报全' : '' }}</p></div>
            <div class="legend"><span><i class="lg-in"></i>输入</span><span><i class="lg-out"></i>输出</span><span><i class="lg-total"></i>仅总量</span></div>
          </header>
          <div class="bars">
            <button v-for="p in trend" :key="p.month" type="button" class="bar-col" :class="{ active: p.month === month }" @click="month = p.month">
              <span class="bar-value">{{ p.total == null ? '—' : compact(p.total) }}{{ p.missing ? '*' : '' }}</span>
              <span class="bar-track">
                <span class="bar" :class="{ solo: p.input == null }" :style="{ height: barHeight(p.total) }">
                  <i v-if="p.input != null && p.total" class="bar-out" :style="{ height: (100 * p.output / p.total) + '%' }"></i>
                </span>
              </span>
              <span class="bar-label">{{ shortMonth(p.month) }}</span>
            </button>
          </div>
        </section>

        <!-- 服务商占比 -->
        <section class="card">
          <header class="card-head"><div><h3>服务商占比</h3><p>{{ monthLabel }}{{ provider ? ` · 已筛选 ${provider}` : '' }}</p></div></header>
          <div v-if="providerGroups.length && summary.total" class="donut-wrap">
            <div class="donut" :style="{ background: donutBg }">
              <div class="donut-hole"><b>{{ compact(summary.total) }}</b><span>Token</span></div>
            </div>
            <ul class="donut-legend">
              <li v-for="g in providerGroups" :key="g.key" :style="{ '--c': providerColor(g.key) }">
                <i></i><span>{{ g.key }}</span><b>{{ compact(g.total) }}</b><em>{{ pct(g.total, summary.total) }}</em>
              </li>
            </ul>
          </div>
          <div v-else class="mini-empty">本月暂无可统计的用量</div>
        </section>

        <!-- 资源清单 -->
        <section class="card span-2">
          <header class="card-head">
            <div><h3>套餐与接口</h3><p>共 {{ resources.length }} 项 · 按本月用量排序</p></div>
            <div class="seg" role="tablist" aria-label="资源类型">
              <button v-for="t in typeTabs" :key="t.value" type="button" role="tab" :aria-selected="type === t.value" :class="{ on: type === t.value }" @click="type = t.value">{{ t.label }}<span>{{ t.count }}</span></button>
            </div>
          </header>
          <div v-if="resources.length" class="tiles">
            <article v-for="g in resources" :key="g.key" class="tile" :style="{ '--c': providerColor(g.source.provider) }">
              <header>
                <span class="logo">{{ initials(g.source.provider) }}</span>
                <div class="tile-name"><strong :title="g.source.name">{{ g.source.name }}</strong><small>{{ g.source.provider }}</small></div>
                <span class="tag" :class="g.source.type === 'API' ? 'tag-api' : 'tag-sub'">{{ g.source.type === 'API' ? 'API' : '订阅' }}</span>
              </header>
              <div class="tile-num">
                <b :title="exact(g.total)">{{ compact(g.total) }}</b><span>Token</span>
                <em v-if="g.total != null && summary.total">{{ pct(g.total, summary.total) }}</em>
              </div>
              <div class="meter"><i :style="{ width: share(g.total, resourcePeak) }"></i></div>
              <div class="tile-foot">
                <span class="channel" :class="isOfficial(g.source.channel) ? 'official' : 'relay'">{{ isOfficial(g.source.channel) ? '官方' : '中转' }}<template v-if="!isOfficial(g.source.channel)"> · {{ g.source.channel }}</template></span>
                <span v-for="p in g.projectList" :key="p" class="proj">{{ p }}</span>
              </div>
              <small v-if="g.missing" class="tile-warn">{{ g.missing }} 条记录用量待补全</small>
            </article>
          </div>
          <div v-else class="mini-empty">{{ hasMonth ? '该类型下暂无记录' : '本月暂无记录，可切换月份查看' }}</div>
        </section>

        <!-- 项目排行 + 渠道 -->
        <section class="card">
          <header class="card-head"><div><h3>项目用量排行</h3><p>按分摊后的 Token 统计</p></div></header>
          <ol v-if="projectGroups.length" class="rank">
            <li v-for="(g, i) in projectGroups" :key="g.key">
              <span class="rank-no" :class="'r' + (i + 1)">{{ i + 1 }}</span>
              <div class="rank-body">
                <div class="rank-line"><strong>{{ g.key || '未分配' }}</strong><b>{{ compact(g.total) }}</b></div>
                <div class="rank-bar"><i :style="{ width: share(g.total, projectGroups[0].total) }"></i></div>
                <small>{{ g.resourceCount }} 个套餐 / 接口<template v-if="g.total != null && summary.total"> · 占 {{ pct(g.total, summary.total) }}</template></small>
              </div>
            </li>
          </ol>
          <div v-else class="mini-empty">本月暂无项目数据</div>

          <div v-if="channelGroups.length" class="channels">
            <h4>渠道分布</h4>
            <div class="channel-bar">
              <i v-for="g in channelGroups" :key="g.key" :class="isOfficial(g.key) ? 'official' : 'relay'" :style="{ flexGrow: g.total || 0 }" :title="`${g.key}：${exact(g.total)}`"></i>
            </div>
            <ul>
              <li v-for="g in channelGroups" :key="g.key"><i :class="isOfficial(g.key) ? 'official' : 'relay'"></i>{{ g.key }}<b>{{ compact(g.total) }}</b></li>
            </ul>
          </div>
        </section>
      </div>
    </template>

    </template>

    <p v-if="view === 'usage'" class="foot">按香港时间（UTC+8）自然月统计 · Token 数据保存在当前浏览器，未写入企业数据库 · 请勿粘贴 API 密钥</p>
    <p v-else class="foot">账号与月费保存在企业数据库 · 仅开发／IT 部与系统管理员可见 · 密码按需读取，不随列表下发 · 不同币种分别汇总</p>

    <!-- 导入抽屉 -->
    <el-drawer v-model="drawer" class="ai-import-drawer" size="min(640px, 100vw)" :with-header="false" append-to-body>
      <div class="imp">
        <header class="imp-head">
          <div><h3>导入月报</h3><p>从 Excel 选中数据区域复制后直接粘贴，导入后会替换当前数据。</p></div>
          <button type="button" class="btn-icon dark" aria-label="关闭" @click="drawer = false">✕</button>
        </header>
        <div class="imp-body">
          <div class="imp-cols">
            <div class="imp-cols-head"><span>列顺序（制表符分隔，可带表头）</span><button type="button" @click="copyHeaders">{{ copied ? '已复制' : '复制表头' }}</button></div>
            <div class="imp-col-list"><span v-for="(h, i) in headers" :key="h"><em>{{ i + 1 }}</em>{{ h }}</span></div>
          </div>
          <ul class="imp-tips">
            <li>每月、每个套餐或接口按项目分行，只填分摊后的用量，不要粘贴汇总行。</li>
            <li>月份写 <code>YYYY-MM</code>；类型写「订阅」或「API」；渠道写「官方」或中转站名称。</li>
            <li>可以只填总 Token；用量未知请留空，填 0 表示确实没有用量。</li>
          </ul>
          <textarea v-model="draft" class="imp-area" spellcheck="false" aria-label="月报数据" placeholder="在此粘贴从 Excel 复制的内容…"></textarea>
          <div v-if="draft.trim()" class="imp-check" :class="check.error ? 'bad' : 'good'">
            <template v-if="check.error">✕ {{ check.error }}</template>
            <template v-else>✓ 识别 {{ check.rows }} 行 · {{ check.months }} 个月 · {{ check.resources }} 个套餐 / 接口 · {{ check.projects }} 个项目</template>
          </div>
        </div>
        <footer class="imp-foot">
          <button type="button" class="btn-line" @click="drawer = false">取消</button>
          <button type="button" class="btn-dark" :disabled="!draft.trim() || !!check.error" @click="applyDraft">导入并查看</button>
        </footer>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { businessDateTimeInputValue } from '@/utils/dateTime'
import { breakdown, compact, headers, isOfficial, moneyList, parseUsage, providerColor, providers, sampleText, shiftMonth, summarize } from './aiUsage'
import { useAiAccounts } from './aiAccounts'
import AiAccounts from './AiAccounts.vue'

const STORE_KEY = 'xinshi.aiUsage.draft.v1'
const thisMonth = () => businessDateTimeInputValue().slice(0, 7)

const rows = ref([])
const demo = ref(false)
const month = ref(thisMonth())
const provider = ref('')
const type = ref('all')
const drawer = ref(false)
const draft = ref('')
const copied = ref(false)
const VIEW_KEY = 'xinshi.aiUsage.view'
const view = ref(localStorage.getItem(VIEW_KEY) === 'accounts' ? 'accounts' : 'usage')
const accountsRef = ref()
const accounts = useAiAccounts(month)
watch(view, value => {
  localStorage.setItem(VIEW_KEY, value)
  if (value === 'accounts' && !accounts.loaded.value && !accounts.loading.value) accounts.loadAccounts()
}, { immediate: true })
const accountChips = computed(() => {
  const counts = { all: accounts.accounts.value.filter(a => a.status === '使用中').length }
  for (const a of accounts.accounts.value) if (a.status === '使用中') counts[a.provider] = (counts[a.provider] || 0) + 1
  return counts
})

// 恢复上次导入（示例数据不保存）
try {
  const saved = localStorage.getItem(STORE_KEY)
  if (saved) load(saved, false)
} catch { localStorage.removeItem(STORE_KEY) }

function load(text, isDemo) {
  rows.value = parseUsage(text)
  demo.value = isDemo
  month.value = rows.value.reduce((latest, row) => row.month > latest ? row.month : latest, '')
  provider.value = ''
  type.value = 'all'
}

const exact = v => v == null ? '未提供' : v.toLocaleString('zh-CN') + ' Token'
const pct = (v, base) => base ? (100 * (v || 0) / base).toFixed(1) + '%' : '—'
const share = (v, base) => base ? Math.max(2, 100 * (v || 0) / base) + '%' : '0%'
const initials = name => name.split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const shortMonth = m => { const [y, mm] = m.split('-'); return mm === '01' ? `${y.slice(2)}年1月` : `${Number(mm)}月` }
const monthLabel = computed(() => { const [y, m] = month.value.split('-'); return `${y} 年 ${Number(m)} 月` })

const byProvider = computed(() => rows.value.filter(r => !provider.value || r.provider === provider.value))
const monthAll = computed(() => rows.value.filter(r => r.month === month.value))
const current = computed(() => byProvider.value.filter(r => r.month === month.value))
const hasMonth = computed(() => current.value.length > 0)
const summary = computed(() => summarize(current.value))
const monthTotalAll = computed(() => summarize(monthAll.value).total)
const partialSplit = computed(() => summary.value.total != null && summary.value.input == null)

const delta = computed(() => {
  const prev = summarize(byProvider.value.filter(r => r.month === shiftMonth(month.value, -1))).total
  return prev && summary.value.total != null ? 100 * (summary.value.total - prev) / prev : null
})
const inputShare = computed(() => {
  const { input, total } = summary.value
  return input != null && total ? 100 * input / total : null
})

const stats = computed(() => {
  const list = current.value
  const uniq = (items, fn) => new Set(items.map(fn)).size
  const sub = list.filter(r => r.type === '订阅'), api = list.filter(r => r.type === 'API')
  return {
    sub: uniq(sub, r => r.resource), subProviders: uniq(sub, r => r.provider),
    api: uniq(api, r => r.resource),
    official: uniq(api.filter(r => isOfficial(r.channel)), r => r.resource),
    relay: uniq(api.filter(r => !isOfficial(r.channel)), r => r.resource),
    projects: uniq(list, r => r.project || '未分配')
  }
})

const providerChips = computed(() => {
  const names = [...new Set([...providers, ...rows.value.map(r => r.provider), ...accounts.accounts.value.map(a => a.provider)])]
  return names.map(name => ({ name, total: summarize(monthAll.value.filter(r => r.provider === name)).total }))
})

const trend = computed(() => Array.from({ length: 6 }, (_, i) => {
  const key = shiftMonth(month.value, i - 5)
  return { month: key, ...summarize(byProvider.value.filter(r => r.month === key)) }
}))
const peak = computed(() => Math.max(0, ...trend.value.map(p => p.total ?? 0)))
const barHeight = v => (v == null || !peak.value) ? '0%' : Math.max(3, 100 * v / peak.value) + '%'

const providerGroups = computed(() => breakdown(current.value, 'provider').filter(g => g.total))
const donutBg = computed(() => {
  let acc = 0
  const total = summary.value.total || 1
  const stops = providerGroups.value.map(g => {
    const start = acc; acc += 100 * g.total / total
    return `${providerColor(g.key)} ${start}% ${acc}%`
  })
  return `conic-gradient(${stops.join(', ')})`
})

const allResources = computed(() => breakdown(current.value, 'resource'))
const typeTabs = computed(() => [
  { value: 'all', label: '全部', count: allResources.value.length },
  { value: '订阅', label: '订阅', count: allResources.value.filter(g => g.source.type === '订阅').length },
  { value: 'API', label: 'API', count: allResources.value.filter(g => g.source.type === 'API').length }
])
const resources = computed(() => allResources.value.filter(g => type.value === 'all' || g.source.type === type.value))
const resourcePeak = computed(() => Math.max(0, ...resources.value.map(g => g.total ?? 0)))
const projectGroups = computed(() => breakdown(current.value, 'project'))
const topProject = computed(() => projectGroups.value[0]?.total ? (projectGroups.value[0].key || '未分配') : '')
const channelGroups = computed(() => breakdown(current.value, 'channel').filter(g => g.total))

// 导入
const check = computed(() => {
  if (!draft.value.trim()) return {}
  try {
    const list = parseUsage(draft.value)
    const n = fn => new Set(list.map(fn)).size
    return { rows: list.length, months: n(r => r.month), resources: n(r => r.resource), projects: n(r => r.project || '未分配') }
  } catch (e) { return { error: e.message } }
})
watch(drawer, open => { if (!open) copied.value = false })

function openImport() {
  if (demo.value) draft.value = ''
  drawer.value = true
}
function applyDraft() {
  load(draft.value, false)
  localStorage.setItem(STORE_KEY, draft.value)
  drawer.value = false
  ElMessage.success(`已导入 ${rows.value.length} 条记录`)
}
async function copyHeaders() {
  try { await navigator.clipboard.writeText(headers.join('\t')); copied.value = true } catch { ElMessage.warning('复制失败，请手动输入表头') }
}
function loadSample() { load(sampleText(thisMonth()), true) }
async function clear() {
  if (!demo.value) {
    try { await ElMessageBox.confirm('将清空当前浏览器中保存的月报数据，是否继续？', '清空数据', { type: 'warning' }) } catch { return }
    localStorage.removeItem(STORE_KEY)
    draft.value = ''
  }
  rows.value = []
  demo.value = false
  provider.value = ''
  month.value = thisMonth()
}
function onCommand(cmd) { cmd === 'sample' ? loadSample() : clear() }
</script>

<style scoped>
.ai-hub {
  --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb;
  --in: #6366f1; --out: #22d3ee;
  display: flex; flex-direction: column; gap: 16px; min-width: 0;
  color: var(--ink); font-variant-numeric: tabular-nums;
}
button { font: inherit; cursor: pointer; }
h1, h2, h3, h4, p { margin: 0; }

/* hero */
.hero { position: relative; overflow: hidden; border-radius: 20px; padding: 28px 28px 22px; color: #e2e8f0;
  background: radial-gradient(120% 140% at 0% 0%, #1e1b4b 0%, #0b1020 55%, #05070f 100%); }
.hero-glow { position: absolute; inset: -40% -10% auto auto; width: 620px; height: 420px; pointer-events: none;
  background: radial-gradient(closest-side, rgba(99,102,241,.45), transparent 70%), radial-gradient(closest-side at 70% 60%, rgba(34,211,238,.28), transparent 70%); filter: blur(10px); }
.hero-top { position: relative; display: flex; justify-content: space-between; gap: 24px; flex-wrap: wrap; }
.views { display: inline-flex; gap: 4px; padding: 4px; border-radius: 999px; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.1); }
.views button { display: inline-flex; align-items: center; gap: 8px; border: 0; padding: 6px 14px; border-radius: 999px; background: transparent; color: #94a3b8; font-size: 13px; }
.views button:hover { color: #e2e8f0; }
.views button.on { color: #fff; background: rgba(99,102,241,.35); box-shadow: inset 0 0 0 1px rgba(165,180,252,.4); }
.views button:not(.on) .pulse { display: none; }
.kpi strong.money { font-size: 30px; }
.kpi strong.warn { color: #fcd34d; }
.eyebrow { display: inline-flex; align-items: center; gap: 8px; padding: 4px 10px; border-radius: 999px; font-size: 12px; letter-spacing: .08em;
  color: #c7d2fe; background: rgba(99,102,241,.16); border: 1px solid rgba(129,140,248,.3); }
.pulse { width: 6px; height: 6px; border-radius: 50%; background: #22d3ee; box-shadow: 0 0 0 0 rgba(34,211,238,.6); animation: pulse 2s infinite; }
@keyframes pulse { 70% { box-shadow: 0 0 0 8px rgba(34,211,238,0) } 100% { box-shadow: 0 0 0 0 rgba(34,211,238,0) } }
.hero-title h1 { margin-top: 12px; font-size: 28px; font-weight: 700; letter-spacing: -.01em; color: #fff; }
.hero-title p { margin-top: 6px; font-size: 14px; color: #94a3b8; }
.hero-actions { display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.stepper { display: flex; align-items: center; height: 40px; border-radius: 12px; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); }
.stepper > button { width: 36px; height: 100%; border: 0; background: transparent; color: #cbd5e1; font-size: 20px; line-height: 1; }
.stepper > button:hover { color: #fff; background: rgba(255,255,255,.06); }
.stepper-picker { width: 136px !important; }
.stepper-picker :deep(.el-input__wrapper) { background: transparent; box-shadow: none !important; padding: 0 4px; }
.stepper-picker :deep(.el-input__inner) { color: #fff; font-weight: 600; text-align: center; cursor: pointer; }
.stepper-picker :deep(.el-input__prefix) { display: none; }
.btn-light, .btn-dark, .btn-line { display: inline-flex; align-items: center; gap: 8px; height: 40px; padding: 0 18px; border-radius: 12px; font-weight: 600; font-size: 14px; transition: transform .15s, box-shadow .15s, background .15s; }
.btn-light { border: 0; color: var(--ink); background: #fff; box-shadow: 0 6px 20px rgba(99,102,241,.35); }
.btn-light:hover { transform: translateY(-1px); }
.btn-light svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.btn-icon { width: 40px; height: 40px; border-radius: 12px; border: 1px solid rgba(255,255,255,.14); background: rgba(255,255,255,.06); color: #e2e8f0; font-size: 18px; }
.btn-icon:hover { background: rgba(255,255,255,.12); }
.btn-icon.dark { border-color: var(--line); background: #fff; color: var(--mute); font-size: 14px; }
.btn-dark { border: 0; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); box-shadow: 0 6px 18px rgba(79,70,229,.3); }
.btn-dark:hover:not(:disabled) { transform: translateY(-1px); }
.btn-dark:disabled { opacity: .45; cursor: not-allowed; box-shadow: none; }
.btn-line { border: 1px solid var(--line); color: var(--ink-2); background: #fff; }
.btn-line:hover { border-color: #c7cbe0; }

.kpis { position: relative; margin-top: 26px; display: grid; gap: 12px; grid-template-columns: 1.4fr repeat(4, 1fr); }
.kpi { display: flex; flex-direction: column; gap: 6px; min-width: 0; padding: 16px 18px; border-radius: 16px;
  background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.09); backdrop-filter: blur(6px); }
.kpi-label { font-size: 12px; color: #94a3b8; letter-spacing: .02em; }
.kpi strong { font-size: 26px; font-weight: 700; color: #fff; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi-main { background: linear-gradient(135deg, rgba(99,102,241,.28), rgba(34,211,238,.12)); border-color: rgba(129,140,248,.35); }
.kpi-main strong { font-size: 40px; letter-spacing: -.02em; background: linear-gradient(90deg, #fff, #c7d2fe); -webkit-background-clip: text; background-clip: text; color: transparent; }
.kpi-sub { font-size: 12px; color: #8391a7; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pair em { margin: 0 6px; font-style: normal; color: #475569; font-weight: 400; }
.delta { align-self: flex-start; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.delta em { font-style: normal; font-weight: 400; opacity: .75; margin-left: 2px; }
.delta.up { color: #86efac; background: rgba(34,197,94,.14); }
.delta.down { color: #fca5a5; background: rgba(239,68,68,.14); }
.split { height: 6px; border-radius: 6px; background: var(--out); overflow: hidden; margin-top: 2px; }
.split i { display: block; height: 100%; background: var(--in); }
.split.off { background: rgba(255,255,255,.1); }

/* chips */
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip { --c: #0b1020; display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 14px; border-radius: 999px;
  border: 1px solid var(--line); background: #fff; color: var(--ink-2); font-size: 13px; transition: all .15s; }
.chip:hover { border-color: var(--c); }
.chip b { font-weight: 600; color: var(--mute); font-size: 12px; }
.chip .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--c); }
.chip.on { background: var(--c); border-color: var(--c); color: #fff; box-shadow: 0 4px 14px color-mix(in srgb, var(--c) 35%, transparent); }
.chip.on b { color: rgba(255,255,255,.8); }
.chip.on .dot { background: #fff; }

.banner { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 16px; border-radius: 12px; font-size: 13px; }
.banner span + span::before { content: '·'; margin-right: 12px; }
.banner.demo { color: #3730a3; background: #eef2ff; border: 1px dashed #a5b4fc; }
.banner.demo b { margin: 0 2px; }
.banner.demo button { margin-left: auto; border: 0; background: #4f46e5; color: #fff; padding: 4px 12px; border-radius: 8px; font-size: 12px; }
.banner.warn { color: #92400e; background: #fffbeb; border: 1px solid #fde68a; }

/* onboarding */
.onboard { display: flex; flex-direction: column; align-items: center; text-align: center; padding: 48px 24px 52px; border-radius: 20px; background: #fff; border: 1px solid var(--line); }
.onboard-art { display: flex; margin-bottom: 22px; }
.orb { --c: #000; width: 52px; height: 52px; margin-left: -10px; border-radius: 50%; display: grid; place-items: center; color: #fff; font-weight: 700; font-size: 15px;
  background: var(--c); border: 3px solid #fff; box-shadow: 0 8px 20px color-mix(in srgb, var(--c) 35%, transparent);
  animation: float 3.6s ease-in-out infinite; animation-delay: calc(var(--i) * .25s); }
.orb:first-child { margin-left: 0; }
@keyframes float { 50% { transform: translateY(-6px) } }
.onboard h2 { font-size: 20px; }
.onboard > p { margin-top: 8px; color: var(--mute); font-size: 14px; max-width: 520px; }
.steps { list-style: none; padding: 0; margin: 26px 0 0; display: grid; grid-template-columns: repeat(3, minmax(0, 220px)); gap: 12px; }
.steps li { display: flex; gap: 10px; align-items: flex-start; text-align: left; padding: 14px; border-radius: 14px; background: var(--bg); font-size: 13px; color: var(--ink-2); }
.steps b { flex: none; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; color: #fff; background: linear-gradient(135deg, #4f46e5, #0ea5e9); }
.onboard-actions { display: flex; gap: 10px; margin-top: 26px; }

/* cards */
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.card-head h3 { font-size: 16px; font-weight: 650; }
.card-head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 40px 0; text-align: center; color: #94a3b8; font-size: 13px; background: repeating-linear-gradient(135deg, #fafbfd 0 10px, #f5f6fa 10px 20px); border-radius: 12px; }

.legend { display: flex; gap: 14px; font-size: 12px; color: var(--mute); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.lg-in { background: var(--in); } .lg-out { background: var(--out); } .lg-total { background: #a5b4fc; }

.bars { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; height: 248px; }
.bar-col { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 10px 0 8px; border: 0; border-radius: 14px; background: transparent; transition: background .15s; }
.bar-col:hover { background: var(--bg); }
.bar-col.active { background: linear-gradient(180deg, #eef2ff, #f8fafc); }
.bar-value { font-size: 12px; font-weight: 600; color: var(--ink-2); }
.bar-col.active .bar-value { color: #4f46e5; }
.bar-track { flex: 1; width: 100%; max-width: 56px; display: flex; align-items: flex-end; border-radius: 10px; background: repeating-linear-gradient(0deg, transparent 0 23px, #f1f3f8 23px 24px); }
.bar { position: relative; width: 100%; display: flex; flex-direction: column; justify-content: flex-start; overflow: hidden; border-radius: 10px 10px 4px 4px; background: var(--in); transition: height .45s cubic-bezier(.2,.8,.2,1); opacity: .55; }
.bar.solo { background: #a5b4fc; }
.bar-out { display: block; width: 100%; background: var(--out); }
.bar-col:hover .bar, .bar-col.active .bar { opacity: 1; }
.bar-col.active .bar { box-shadow: 0 8px 20px rgba(79,70,229,.28); }
.bar-label { font-size: 12px; color: var(--mute); }
.bar-col.active .bar-label { color: var(--ink); font-weight: 600; }

.donut-wrap { display: flex; flex-direction: column; align-items: center; gap: 18px; }
.donut { width: 168px; height: 168px; border-radius: 50%; display: grid; place-items: center; }
.donut-hole { width: 112px; height: 112px; border-radius: 50%; background: #fff; display: flex; flex-direction: column; align-items: center; justify-content: center; box-shadow: inset 0 0 0 1px var(--line); }
.donut-hole b { font-size: 22px; }
.donut-hole span { font-size: 12px; color: var(--mute); }
.donut-legend { list-style: none; margin: 0; padding: 0; width: 100%; display: flex; flex-direction: column; gap: 4px; }
.donut-legend li { display: grid; grid-template-columns: 10px 1fr auto 52px; align-items: center; gap: 10px; padding: 7px 8px; border-radius: 8px; font-size: 13px; }
.donut-legend li:hover { background: var(--bg); }
.donut-legend i { width: 10px; height: 10px; border-radius: 3px; background: var(--c); }
.donut-legend b { font-weight: 600; }
.donut-legend em { font-style: normal; color: var(--mute); text-align: right; font-size: 12px; }

.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button span { margin-left: 6px; font-size: 11px; color: #94a3b8; }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }

.tiles { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); }
.tile { --c: #000; position: relative; display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 16px; border-radius: 14px; border: 1px solid var(--line); background: #fff; overflow: hidden; transition: transform .15s, box-shadow .15s, border-color .15s; }
.tile::before { content: ''; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--c); }
.tile:hover { transform: translateY(-2px); border-color: color-mix(in srgb, var(--c) 40%, var(--line)); box-shadow: 0 10px 24px rgba(15,23,42,.07); }
.tile header { display: flex; align-items: center; gap: 10px; }
.logo { flex: none; width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: var(--c); }
.tile-name { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.tile-name strong { font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-name small { font-size: 12px; color: var(--mute); }
.tag { flex: none; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag-sub { color: #7c3aed; background: #f5f3ff; }
.tag-api { color: #0369a1; background: #e0f2fe; }
.tile-num { display: flex; align-items: baseline; gap: 6px; }
.tile-num b { font-size: 24px; font-weight: 700; letter-spacing: -.01em; }
.tile-num span { font-size: 12px; color: var(--mute); }
.tile-num em { margin-left: auto; font-style: normal; font-size: 12px; font-weight: 600; color: var(--c); }
.meter { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, color-mix(in srgb, var(--c) 55%, #fff), var(--c)); }
.tile-foot { display: flex; flex-wrap: wrap; gap: 6px; }
.channel, .proj { padding: 2px 8px; border-radius: 999px; font-size: 11px; }
.channel.official { color: #047857; background: #ecfdf5; }
.channel.relay { color: #b45309; background: #fffbeb; }
.proj { color: var(--ink-2); background: var(--bg); }
.tile-warn { font-size: 11px; color: #b45309; }

.rank { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 14px; }
.rank li { display: flex; gap: 12px; align-items: flex-start; }
.rank-no { flex: none; width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: var(--mute); background: var(--bg); }
.rank-no.r1 { color: #fff; background: linear-gradient(135deg, #f59e0b, #f97316); }
.rank-no.r2 { color: #fff; background: linear-gradient(135deg, #94a3b8, #64748b); }
.rank-no.r3 { color: #fff; background: linear-gradient(135deg, #d97706, #92400e); }
.rank-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.rank-line { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.rank-line strong { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rank-bar { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.rank-bar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, var(--in), var(--out)); }
.rank-body small { font-size: 11px; color: var(--mute); }

.channels { margin-top: 22px; padding-top: 18px; border-top: 1px dashed var(--line); }
.channels h4 { font-size: 13px; font-weight: 600; margin-bottom: 10px; }
.channel-bar { display: flex; gap: 3px; height: 10px; border-radius: 6px; overflow: hidden; }
.channel-bar i { flex-basis: 0; min-width: 4px; }
.channels i.official { background: #10b981; }
.channels i.relay { background: #f59e0b; }
.channels ul { list-style: none; margin: 10px 0 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--ink-2); }
.channels li { display: flex; align-items: center; gap: 8px; }
.channels li i { width: 8px; height: 8px; border-radius: 50%; }
.channels li b { margin-left: auto; font-weight: 600; }

.foot { font-size: 12px; color: #94a3b8; text-align: center; }

/* import drawer */
.imp { height: 100%; display: flex; flex-direction: column; color: var(--ink, #0b1020); }
.imp-head { display: flex; justify-content: space-between; gap: 16px; padding: 24px 24px 18px; border-bottom: 1px solid #e7eaf0; }
.imp-head h3 { font-size: 18px; }
.imp-head p { margin-top: 6px; font-size: 13px; color: #64748b; }
.imp-body { flex: 1; min-height: 0; overflow-y: auto; padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; }
.imp-cols { padding: 14px; border-radius: 14px; background: #f6f7fb; }
.imp-cols-head { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: #64748b; margin-bottom: 10px; }
.imp-cols-head button { border: 0; background: #fff; color: #4f46e5; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 8px; box-shadow: 0 1px 2px rgba(15,23,42,.08); }
.imp-col-list { display: flex; flex-wrap: wrap; gap: 6px; }
.imp-col-list span { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px 4px 4px; border-radius: 8px; background: #fff; border: 1px solid #e7eaf0; font-size: 12px; }
.imp-col-list em { font-style: normal; width: 18px; height: 18px; border-radius: 5px; display: grid; place-items: center; font-size: 11px; color: #fff; background: #6366f1; }
.imp-tips { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: #475569; line-height: 1.6; }
.imp-tips code { padding: 1px 6px; border-radius: 4px; background: #eef2ff; color: #4338ca; font-size: 12px; }
.imp-area { flex: 1; min-height: 220px; width: 100%; box-sizing: border-box; resize: vertical; padding: 14px; border-radius: 14px; border: 1.5px dashed #c7cbe0; background: #fcfcfe;
  font: 12px/1.7 ui-monospace, SFMono-Regular, Consolas, monospace; color: #0b1020; outline: none; transition: border-color .15s, background .15s; }
.imp-area:focus { border-style: solid; border-color: #6366f1; background: #fff; box-shadow: 0 0 0 4px rgba(99,102,241,.1); }
.imp-check { padding: 10px 14px; border-radius: 10px; font-size: 13px; font-weight: 500; }
.imp-check.good { color: #047857; background: #ecfdf5; }
.imp-check.bad { color: #b91c1c; background: #fef2f2; }
.imp-foot { display: flex; justify-content: flex-end; gap: 10px; padding: 16px 24px; border-top: 1px solid #e7eaf0; background: #fafbfd; }

@media (max-width: 1280px) { .kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); } .kpi-main { grid-column: span 3; } }
@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
@media (max-width: 720px) {
  .hero { padding: 22px 18px; } .hero-title h1 { font-size: 22px; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .kpi-main { grid-column: span 2; }
  .steps { grid-template-columns: minmax(0, 1fr); } .bars { gap: 4px; }
}
</style>

<style>
.ai-import-drawer .el-drawer__body { padding: 0; }
</style>
