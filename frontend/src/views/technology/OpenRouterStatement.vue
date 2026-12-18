<template>
  <section class="or-card" aria-label="OpenRouter 对账">
    <header class="or-head">
      <div class="or-title">
        <span class="or-logo">OR</span>
        <div class="or-name">
          <div class="or-name-row">
            <h3>OpenRouter 对账</h3>
            <span v-if="data" class="or-badge" :class="syncedTarget ? 'ok' : 'wait'">
              <i></i>{{ syncedTarget ? '已同步' : '待同步' }}
            </span>
            <span v-if="data?.difference" class="or-badge diff" :title="`官网余额与「累计充值 − 额度消耗」相差 ${usd(data.difference)}`">
              差额 {{ usd(data.difference) }}
            </span>
            <el-tooltip placement="bottom" :content="helpTooltip">
              <span class="or-help" tabindex="0" aria-label="对账口径说明">?</span>
            </el-tooltip>
          </div>
          <small v-if="data">截至 {{ data.asOf }} · {{ data.rows.length }} 个月 · {{ targetCurrency }}</small>
          <small v-else>导入 OpenRouter 导出的 CSV 对账文件以同步平台与 BYOK 用量</small>
        </div>
      </div>

      <div class="or-actions">
        <button v-if="data" type="button" class="or-btn ghost" :class="{ on: detailOpen }" @click="detailOpen = !detailOpen">
          {{ detailOpen ? '收起明细' : '查看明细' }}
        </button>
        <button type="button" class="or-btn ghost" :class="{ on: importOpen }" @click="importOpen = !importOpen">
          {{ data ? '更新数据' : '导入数据' }}
        </button>
        <button v-if="data && store" type="button" class="or-btn primary" :disabled="syncing" @click="syncToDb(false)">
          {{ syncing ? '同步中…' : syncedTarget ? '重新同步' : '同步到统计' }}
        </button>
      </div>
      <input ref="picker" hidden type="file" multiple accept=".csv" @change="loadFiles" />
    </header>

    <div v-if="error" class="or-err" role="alert">{{ error }}</div>

    <!-- 紧凑四列核心指标 -->
    <div v-if="data" class="or-kpis">
      <div class="or-kpi main">
        <span>平台额度消耗</span>
        <strong :title="usdExact(data.credits)">{{ usd(data.credits) }}</strong>
        <small>{{ compact(data.platformRequests) }} 次非 BYOK 请求</small>
      </div>
      <div class="or-kpi">
        <span>BYOK 用量参考</span>
        <strong :title="usdExact(data.byok)">{{ usd(data.byok) }}</strong>
        <small>{{ compact(data.byokRequests) }} 次请求 · 供应商计费</small>
      </div>
      <div class="or-kpi">
        <span>当前余额</span>
        <strong :title="usdExact(data.balance)">{{ usd(data.balance) }}</strong>
        <small>累计充值 {{ usd(data.funded) }} · {{ data.transactions.length }} 笔</small>
      </div>
      <div class="or-kpi">
        <span>全期 Token</span>
        <strong :title="`${num(data.input + data.output)} Token`">{{ compact(data.input + data.output) }}</strong>
        <small>入 {{ compact(data.input) }} · 出 {{ compact(data.output) }}</small>
      </div>
    </div>

    <!-- 按需展开：导入 / 粘贴 -->
    <div v-if="importOpen" class="or-panel">
      <div class="or-panel-head">
        <strong>导入或更新对账 CSV</strong>
        <div class="or-panel-actions">
          <button type="button" class="or-btn primary sm" @click="picker.click()">选择 CSV 文件</button>
          <button type="button" class="or-btn ghost sm" @click="formatOpen = !formatOpen">{{ formatOpen ? '收起格式' : '文件格式' }}</button>
        </div>
      </div>
      <div v-if="formatOpen" class="or-format">
        <p>在 OpenRouter 探索页选择 <b>GMT+8 · Monthly · None</b>，导出 Credits Usage、BYOK Usage、Total Usage、BYOK Requests、Tokens (Prompt)、Tokens (Completion) 六份 CSV，另附余额（<code>as_of,balance_usd</code>）与充值（<code>date,source_time,topup_usd</code>）共 8 份；可选再附按 Model 分组的 2 份 BYOK 明细 CSV。</p>
      </div>
      <el-input v-model="draft" type="textarea" :rows="3" placeholder="或直接粘贴 8 份基础 CSV / 2 份 BYOK 模型 CSV（表间空一行）" aria-label="对账 CSV 文本" />
      <div class="or-panel-foot">
        <button type="button" class="or-btn primary sm" :disabled="!draft.trim()" @click="importText">导入粘贴文本</button>
      </div>
    </div>

    <!-- 按需展开：明细标签页 -->
    <div v-if="data && detailOpen" class="or-panel">
      <div class="or-panel-head">
        <div class="or-seg" role="tablist">
          <button v-if="data.models" type="button" role="tab" :class="{ on: detailTab === 'byok' }" @click="detailTab = 'byok'">BYOK 模型<span>{{ groups.length }}</span></button>
          <button type="button" role="tab" :class="{ on: detailTab === 'months' }" @click="detailTab = 'months'">月度明细<span>{{ data.rows.length }}</span></button>
          <button type="button" role="tab" :class="{ on: detailTab === 'topups' }" @click="detailTab = 'topups'">充值记录<span>{{ data.transactions.length }}</span></button>
        </div>
        <select v-if="detailTab === 'byok' && data.models" v-model="period" class="or-select" aria-label="BYOK 统计月份">
          <option value="">全部月份</option>
          <option v-for="r in data.rows" :key="r.month" :value="r.month">{{ r.month }}</option>
        </select>
      </div>

      <!-- BYOK 模型 -->
      <div v-if="detailTab === 'byok' && data.models" class="or-byok-grid">
        <div v-for="g in groups" :key="g.name" class="or-byok-card">
          <button type="button" class="or-byok-head" @click="expandedGroup = expandedGroup === g.name ? '' : g.name">
            <div>
              <span class="or-byok-name">{{ g.name }}</span>
              <small>{{ compact(g.requests) }} 次请求</small>
            </div>
            <strong :title="usdExact(g.amount)">{{ usd(g.amount) }}</strong>
            <em class="or-caret" :class="{ open: expandedGroup === g.name }">▾</em>
          </button>
          <ul v-if="expandedGroup === g.name" class="or-models">
            <li v-for="m in g.models" :key="m.name">
              <span :title="m.name">{{ m.name }}</span>
              <b :title="usdExact(m.amount)">{{ usd(m.amount) }}</b>
              <small>{{ compact(m.requests) }} 次</small>
            </li>
          </ul>
        </div>
      </div>

      <!-- 月度明细 -->
      <div v-else-if="detailTab === 'months'" class="or-table-wrap">
        <table class="or-table">
          <thead>
            <tr><th>月份</th><th>额度消耗</th><th>平台请求</th><th>BYOK 参考</th><th>BYOK 请求</th><th>输入 Token</th><th>输出 Token</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in data.rows" :key="r.month">
              <td>{{ r.month }}</td>
              <td :title="usdExact(r.credits_usage)">{{ usd(r.credits_usage) }}</td>
              <td>{{ compact(r.platformRequests) }}</td>
              <td :title="usdExact(r.byok_usage)">{{ usd(r.byok_usage) }}</td>
              <td>{{ compact(r.byok_request_count) }}</td>
              <td>{{ compact(r.tokens_prompt) }}</td>
              <td>{{ compact(r.tokens_completion) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 充值明细 -->
      <div v-else-if="detailTab === 'topups'" class="or-table-wrap">
        <table class="or-table">
          <thead><tr><th>日期</th><th>时间</th><th>金额</th></tr></thead>
          <tbody>
            <tr v-for="(t, i) in data.transactions" :key="i">
              <td>{{ t.day }}</td><td>{{ t.time }}</td><td>{{ usd(t.amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { createAiApiTopup } from '@/api/aiSubscriptions'
import { DEFAULT_FX_RATES, compact, convertAmount } from './aiUsage'
import { buildOpenRouterSyncPayload, readStatement, readByokModels, groupByok, loadOpenRouterSnapshot } from './openRouterStatement'

const props = defineProps({
  store: Object,
  displayCurrency: { type: String, default: '' },
  fxRates: { type: Object, default: () => DEFAULT_FX_RATES }
})
const emit = defineEmits(['synced'])

const picker = ref(null)
const draft = ref('')
const data = ref(null)
const error = ref('')
const syncing = ref(false)
const detailOpen = ref(false)
const importOpen = ref(false)
const formatOpen = ref(false)
const detailTab = ref('byok')
const expandedGroup = ref('')

const helpTooltip = '平台扣款计入「OpenRouter 平台」（扣预充值余额）；BYOK 计入后付费供应商接口（Google 含 Vertex AI / AI Studio，GPT 归入 Azure，不扣 OpenRouter 余额）；Token 仅挂在平台侧避免翻倍。'
const num = n => n.toLocaleString('en-US')
const targetCurrency = computed(() => props.displayCurrency || 'USD')
const usd = n => {
  const raw = n / 1e6
  const cur = targetCurrency.value
  const v = cur === 'USD' ? raw : convertAmount(raw, 'USD', cur, props.fxRates)
  const d = cur === 'JPY' ? 0 : (v && Math.abs(v) < 0.01 ? 4 : 2)
  return v.toLocaleString('en-US', { style: 'currency', currency: cur, minimumFractionDigits: cur === 'JPY' ? 0 : 2, maximumFractionDigits: d })
}
const usdExact = n => {
  const raw = (n / 1e6).toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 6 })
  return targetCurrency.value === 'USD' ? raw : `原币 ${raw}`
}
const owner = localStorage.getItem('user_id')
const key = 'xinshi.openrouter.statement.v1.' + owner
const syncKey = 'xinshi.openrouter.synced.v2.' + owner
const period = ref('')
const groups = computed(() => {
  const list = (data.value?.models || []).filter(i => !period.value || i.month === period.value)
  return groupByok(list, 'provider').map(g => ({ ...g, models: groupByok(list.filter(i => i.provider === g.name), 'model') }))
})
const syncedId = ref(owner ? localStorage.getItem(syncKey) || '' : '')
const syncedTarget = computed(() => {
  if (!props.store || !syncedId.value) return ''
  return props.store.endpoints.value.find(e => e.id === syncedId.value)?.name || ''
})
try {
  data.value = loadOpenRouterSnapshot(owner)
  if (!data.value?.models) detailTab.value = 'months'
} catch { error.value = '本机对账数据无法读取，请重新导入。' }

function importText() {
  try {
    save(draft.value.trim().split(/\r?\n(?:[ \t]*\r?\n)+/))
    draft.value = ''
    importOpen.value = false
  } catch (e) { error.value = e.message }
}

function save(contents) {
  if (!owner || owner !== localStorage.getItem('user_id')) throw new Error('请重新登录后导入')
  const detailsOnly = contents.length === 2
  const files = detailsOnly ? [...(JSON.parse(localStorage.getItem(key) || '[]')).slice(0, 8), ...contents] : contents
  const next = readStatement(files.slice(0, 8))
  if (files.length !== 8) next.models = readByokModels(next, files.slice(8))
  localStorage.setItem(key, JSON.stringify(files))
  period.value = ''
  data.value = next
  if (!next.models && detailTab.value === 'byok') detailTab.value = 'months'
  if (props.store) props.store.byokModels.value = next.models || []
  error.value = ''
  if (detailsOnly) return
  localStorage.removeItem(syncKey)
  syncedId.value = ''
}

async function ensureEndpoint(matchFn, payload) {
  const found = props.store.endpoints.value.find(matchFn)
  if (found) return found
  return props.store.save(payload)
}

async function syncToDb(silent = false) {
  if (!data.value || !props.store || syncing.value) return
  if (!props.store.loaded.value) await props.store.load()
  const firstMonth = data.value.rows.at(-1)?.month ? data.value.rows.at(-1).month + '-01' : null
  const months = data.value.rows.map(r => r.month)

  syncing.value = true
  try {
    if (!props.store.loaded.value || props.store.error.value) throw new Error('请先刷新接口数据')
    const legacyIds = props.store.endpoints.value.filter(e => ['Vertex AI（BYOK · Gemini）', 'Azure OpenAI（BYOK · GPT）'].includes(e.name)).map(e => e.id)
    if (props.store.usage.value.some(u => legacyIds.includes(u.endpoint_id) && months.includes(u.month))) {
      throw new Error('所选月份已有旧版拆分账单，为避免重复记账，请先核对旧账单。')
    }
    const target = await ensureEndpoint(
      e => e.id === syncedId.value || (e.provider === 'OpenRouter' && e.status === '使用中' && e.billing_mode === '预充值'),
      {
        provider: 'OpenRouter', name: 'OpenRouter 平台', channel: '官方', account: '', key_hint: '',
        billing_mode: '预充值', currency: 'USD', payment_method: '信用卡', payer_name: '',
        projects: 'OpenRouter 平台', start_date: firstMonth, end_date: null, status: '使用中',
        notes: '由 OpenRouter 对账数据同步创建（仅计平台 Credits Usage，扣预充值余额）'
      }
    )
    const existingTopups = (await props.store.topups(target.id)).items
    const { usage, topups, byokCombined } = buildOpenRouterSyncPayload(data.value, existingTopups)
    if (usage.length) await props.store.saveUsage(target.id, usage, true)
    for (const item of topups) await createAiApiTopup(target.id, item)

    const combinedName = 'OpenRouter BYOK（Vertex / Azure）'
    if (byokCombined.length) {
      const ep = await ensureEndpoint(e => e.name === combinedName, {
        provider: 'OpenRouter', name: combinedName, channel: 'BYOK', account: '', key_hint: 'BYOK',
        billing_mode: '后付费', currency: 'USD', payment_method: '信用卡', payer_name: '',
        projects: 'Google、Azure、其他', start_date: firstMonth, end_date: null, status: '使用中',
        notes: 'OpenRouter BYOK 汇总，不扣 OpenRouter 余额'
      })
      await props.store.saveUsage(ep.id, byokCombined, true)
    }
    await props.store.load()
    localStorage.setItem(syncKey, target.id)
    localStorage.setItem('xinshi.openrouter.synced.v1.' + owner, target.id)
    syncedId.value = target.id
    const latestMonth = data.value.rows[0]?.month || ''
    emit('synced', latestMonth)
    if (!silent) ElMessage.success(`已同步 ${usage.length} 个月平台与 BYOK 用量${topups.length ? `、新增 ${topups.length} 笔充值` : ''}`)
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.toString?.() || e?.message || '同步失败')
  } finally {
    syncing.value = false
  }
}

async function loadFiles(event) {
  const files = [...event.target.files]
  event.target.value = ''
  if (!files.length) return
  try {
    if (![2, 8, 10].includes(files.length) || files.some(f => f.size > 512000)) throw new Error('请选择两份模型、八份基础或全部十份不超过 500 KB 的 CSV')
    save(await Promise.all(files.map(f => f.text())))
    importOpen.value = false
  } catch (e) { error.value = e.message }
}
</script>

<style scoped>
.or-card { --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb; display: flex; flex-direction: column; gap: 14px; padding: 18px 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); color: var(--ink); font-variant-numeric: tabular-nums; min-width: 0; }
button { font: inherit; cursor: pointer; }
h3, p { margin: 0; }

.or-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.or-title { display: flex; align-items: center; gap: 12px; min-width: 0; }
.or-logo { flex: none; width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; background: #6366f1; }
.or-name { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.or-name-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.or-name h3 { font-size: 15px; font-weight: 650; }
.or-name small { font-size: 12px; color: var(--mute); }

.or-badge { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.or-badge i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.or-badge.ok { color: #047857; background: #ecfdf5; }
.or-badge.wait { color: #b45309; background: #fffbeb; }
.or-badge.diff { color: #b45309; background: #fffbeb; }
.or-help { width: 18px; height: 18px; border-radius: 50%; display: grid; place-items: center; font-size: 11px; font-weight: 700; color: var(--mute); background: var(--bg); cursor: help; }
.or-help:hover { color: #4f46e5; background: #eef2ff; }

.or-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.or-btn { height: 32px; padding: 0 12px; border-radius: 9px; font-size: 12px; font-weight: 600; transition: all .15s; }
.or-btn.sm { height: 28px; padding: 0 10px; }
.or-btn.ghost { border: 1px solid var(--line); background: #fff; color: var(--ink-2); }
.or-btn.ghost:hover, .or-btn.ghost.on { border-color: #a5b4fc; color: #4338ca; background: #eef2ff; }
.or-btn.primary { border: 0; background: #4f46e5; color: #fff; }
.or-btn.primary:hover:not(:disabled) { background: #4338ca; }
.or-btn:disabled { opacity: .45; cursor: not-allowed; }

.or-err { padding: 8px 12px; border-radius: 10px; background: #fef2f2; color: #b91c1c; font-size: 12px; }

.or-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.or-kpi { display: flex; flex-direction: column; gap: 4px; padding: 12px 14px; border-radius: 12px; background: var(--bg); min-width: 0; }
.or-kpi.main { background: linear-gradient(135deg, #ecfdf5, #f0fdf4); box-shadow: inset 0 0 0 1px #bbf7d0; }
.or-kpi span { font-size: 12px; color: var(--mute); }
.or-kpi strong { font-size: 20px; font-weight: 700; color: var(--ink); line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.or-kpi.main strong { color: #047857; }
.or-kpi small { font-size: 11px; color: var(--mute); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.or-panel { display: flex; flex-direction: column; gap: 12px; padding-top: 14px; border-top: 1px solid var(--line); }
.or-panel-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.or-panel-head strong { font-size: 13px; color: var(--ink); }
.or-panel-actions { display: flex; gap: 8px; }
.or-panel-foot { display: flex; justify-content: flex-end; }
.or-format { padding: 10px 12px; border-radius: 10px; background: var(--bg); font-size: 12px; color: var(--ink-2); line-height: 1.6; }
.or-format code { padding: 1px 5px; border-radius: 4px; background: #eef2ff; color: #4338ca; font-size: 11px; }

.or-seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.or-seg button { border: 0; background: transparent; padding: 4px 12px; border-radius: 8px; font-size: 12px; color: var(--mute); }
.or-seg button span { margin-left: 5px; font-size: 11px; color: #94a3b8; }
.or-seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.or-select { height: 30px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--line); background: #fff; font-size: 12px; color: var(--ink-2); }

.or-byok-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; align-items: start; }
.or-byok-card { border: 1px solid var(--line); border-radius: 12px; background: #fafbfd; overflow: hidden; }
.or-byok-head { width: 100%; display: flex; align-items: center; gap: 10px; padding: 12px 14px; border: 0; background: transparent; text-align: left; }
.or-byok-head:hover { background: #f1f5f9; }
.or-byok-head > div { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.or-byok-name { font-size: 13px; font-weight: 650; color: var(--ink); }
.or-byok-head small { font-size: 11px; color: var(--mute); }
.or-byok-head strong { font-size: 15px; font-weight: 700; color: var(--ink); white-space: nowrap; }
.or-caret { font-style: normal; font-size: 11px; color: var(--mute); transition: transform .15s; }
.or-caret.open { transform: rotate(180deg); color: #4f46e5; }
.or-models { list-style: none; margin: 0; padding: 6px 14px 10px; border-top: 1px solid var(--line); background: #fff; max-height: 240px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.or-models li { display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 10px; font-size: 12px; }
.or-models span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink-2); }
.or-models b { font-weight: 600; color: var(--ink); }
.or-models small { color: var(--mute); font-size: 11px; }

.or-table-wrap { overflow: auto; max-height: 300px; border: 1px solid var(--line); border-radius: 10px; }
.or-table { width: 100%; border-collapse: collapse; font-size: 12px; text-align: right; white-space: nowrap; }
.or-table th, .or-table td { padding: 8px 12px; border-bottom: 1px solid #f1f5f9; }
.or-table th:first-child, .or-table td:first-child { text-align: left; }
.or-table th { position: sticky; top: 0; background: #f8fafc; color: var(--mute); font-weight: 600; }
.or-table tbody tr:last-child td { border-bottom: 0; }
.or-table tbody tr:hover { background: #fafbfd; }

@media (max-width: 960px) { .or-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 560px) { .or-kpis { grid-template-columns: minmax(0, 1fr); } }
</style>
