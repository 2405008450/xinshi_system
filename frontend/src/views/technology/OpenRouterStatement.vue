<template>
  <section class="statement" aria-label="OpenRouter 对账">
    <header>
      <strong>OpenRouter 对账</strong>
      <span v-if="data">截至 {{ data.asOf }} · {{ targetCurrency }}<template v-if="displayCurrency && displayCurrency !== 'USD'">（按汇率折算）</template></span>
      <small v-if="data && syncedTarget">已同步至「{{ syncedTarget }}」· 计入上方统计与费用汇总</small>
      <small v-else>仅当前浏览器和账号可见 · 尚未同步到上方统计与费用汇总</small>
      <div class="head-actions">
        <button v-if="data && store" type="button" class="sync-btn" :disabled="syncing" @click="syncToDb(false)">
          {{ syncing ? '正在同步…' : syncedTarget ? '重新同步到统计' : '同步到上方统计' }}
        </button>
        <button type="button" @click="picker.click()">{{ data ? '更新对账文件' : '导入对账文件' }}</button>
      </div>
      <input ref="picker" hidden type="file" multiple accept=".csv" @change="loadFiles" />
    </header>
    <p v-if="error" role="alert">{{ error }}</p>
    <details ref="pastePanel">
      <summary>粘贴对账数据</summary>
      <p>依次粘贴八份 CSV 内容，各表之间留一个空行。导入会替换当前账号的本机快照。</p>
      <el-input v-model="draft" type="textarea" :rows="4" aria-label="对账 CSV 文本" />
      <el-button :disabled="!draft.trim()" @click="importText">导入文本</el-button>
    </details>
    <template v-if="data">
      <div class="metrics">
        <div>OpenRouter 额度消耗（{{ data.rows.length }} 个月累计）<b :title="usdExact(data.credits)">{{ usd(data.credits) }}</b>{{ num(data.platformRequests) }} 次非 BYOK 请求</div>
        <div>BYOK 用量参考（{{ data.rows.length }} 个月累计）<b :title="usdExact(data.byok)">{{ usd(data.byok) }}</b>{{ num(data.byokRequests) }} 次请求 · 以供应商账单为准</div>
        <div>当前余额<b :title="usdExact(data.balance)">{{ usd(data.balance) }}</b>累计充值 {{ usd(data.funded) }} · {{ data.transactions.length }} 笔</div>
        <div>全部 Token（{{ data.rows.length }} 个月累计）<b>{{ num(data.input + data.output) }}</b>输入 {{ num(data.input) }} · 输出 {{ num(data.output) }}</div>
      </div>
      <p>平台扣款计入「OpenRouter 平台」（扣预充值余额），BYOK 计入后付费供应商接口（Vertex / Azure，不扣 OpenRouter 余额），Token 仅挂在平台侧避免翻倍。<span v-if="data.difference">官网余额与充值减额度消耗的差额为 {{ usd(data.difference) }}，待核对。</span></p>
      <div v-if="store" class="byok-cfg">
        <span>BYOK 归属：</span>
        <div class="byok-seg">
          <button type="button" :class="{ on: byokMode === 'combined' }" @click="setByokMode('combined')">合并计入 BYOK（Vertex / Azure）</button>
          <button type="button" :class="{ on: byokMode === 'split' }" @click="setByokMode('split')">拆分为 Vertex (Gemini) + Azure (GPT)</button>
        </div>
        <template v-if="byokMode === 'split'">
          <label class="ratio">Vertex (Gemini) <el-input-number v-model="vertexRatio" size="small" :min="0" :max="100" :step="5" controls-position="right" style="width: 92px" /> %</label>
          <span class="ratio-rest">Azure (GPT) {{ 100 - (Number(vertexRatio) || 0) }}%</span>
        </template>
        <button type="button" class="apply-byok" :disabled="syncing" @click="syncToDb(false)">{{ syncing ? '同步中…' : '按此方式同步' }}</button>
      </div>
      <details>
        <summary>月度明细（{{ data.rows.length }} 个月）</summary>
        <div class="scroll">
          <table>
            <thead><tr><th>月份</th><th>额度消耗</th><th>非 BYOK 请求</th><th>BYOK 参考金额</th><th>BYOK 请求</th><th>总请求</th><th>输入 Token</th><th>输出 Token</th></tr></thead>
            <tbody><tr v-for="r in data.rows" :key="r.month">
              <td>{{ r.month }}</td><td :title="usdExact(r.credits_usage)">{{ usd(r.credits_usage) }}</td><td>{{ num(r.platformRequests) }}</td>
              <td :title="usdExact(r.byok_usage)">{{ usd(r.byok_usage) }}</td><td>{{ num(r.byok_request_count) }}</td><td>{{ num(r.requests) }}</td>
              <td>{{ num(r.tokens_prompt) }}</td><td>{{ num(r.tokens_completion) }}</td>
            </tr></tbody>
          </table>
        </div>
      </details>
      <details>
        <summary>充值明细（{{ data.transactions.length }} 笔）</summary>
        <div class="scroll"><div v-for="(t,i) in data.transactions" :key="i" class="transaction">{{ t.day }} {{ t.time }}　{{ usd(t.amount) }}</div></div>
      </details>
    </template>
    <details>
      <summary>对账文件格式</summary>
      <p>在 OpenRouter 探索页选择 GMT+8、Monthly、None，使用同一日期范围导出 Credits Usage、BYOK Usage、Total Usage、BYOK Requests、Tokens (Prompt) 和 Tokens (Completion)。</p>
      <p>另备两份 CSV，余额表头为 as_of,balance_usd，充值表头为 date,source_time,topup_usd。日期为 YYYY-MM-DD，时间为 HH:mm。一次选中全部八份文件，校验通过后替换本机快照。</p>
    </details>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { createAiApiTopup, deleteAiApiUsage } from '@/api/aiSubscriptions'
import { DEFAULT_FX_RATES, convertAmount } from './aiUsage'
import { buildOpenRouterSyncPayload, readStatement } from './openRouterStatement'

const props = defineProps({
  store: Object,
  displayCurrency: { type: String, default: '' },
  fxRates: { type: Object, default: () => DEFAULT_FX_RATES }
})
const emit = defineEmits(['synced'])

const picker = ref(null)
const pastePanel = ref(null)
const draft = ref('')
const data = ref(null)
const error = ref('')
const syncing = ref(false)
const num = n => n.toLocaleString('en-US')
const targetCurrency = computed(() => props.displayCurrency || 'USD')
// 金额以百万分之一美元保存；跟随顶部币种切换与汇率微调实时折算，悬停提示保留精确原币值。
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
const byokCfgKey = 'xinshi.openrouter.byokCfg.v1.' + owner
const savedByokCfg = (() => { try { return JSON.parse(localStorage.getItem(byokCfgKey) || '{}') } catch { return {} } })()
const byokMode = ref(savedByokCfg.mode === 'split' ? 'split' : 'combined')
const vertexRatio = ref(Number.isFinite(Number(savedByokCfg.vertexRatio)) ? Number(savedByokCfg.vertexRatio) : 50)
function setByokMode(mode) { byokMode.value = mode }
const syncedId = ref(owner ? localStorage.getItem(syncKey) || '' : '')
const syncedTarget = computed(() => {
  if (!props.store || !syncedId.value) return ''
  return props.store.endpoints.value.find(e => e.id === syncedId.value)?.name || ''
})
// 本地有未同步的对账数据时（含升级到包含 BYOK 的 v2），等 API 列表加载完自动同步一次。
let autoSynced = false
watch(() => props.store?.loaded.value, loaded => {
  if (!loaded || autoSynced || !data.value || syncedTarget.value) return
  autoSynced = true
  syncToDb(false)
}, { immediate: true })
try {
  const saved = owner && localStorage.getItem(key)
  if (saved) data.value = readStatement(JSON.parse(saved))
} catch { error.value = '本机对账数据无法读取，请重新导入。' }

function importText() {
  try {
    save(draft.value.trim().split(/\r?\n(?:[ \t]*\r?\n)+/))
    draft.value = ''
    pastePanel.value.open = false
  } catch (e) { error.value = e.message }
}

function save(contents) {
  const next = readStatement(contents)
  if (!owner || owner !== localStorage.getItem('user_id')) throw new Error('请重新登录后导入')
  localStorage.setItem(key, JSON.stringify(contents))
  localStorage.removeItem(syncKey)
  syncedId.value = ''
  data.value = next
  error.value = ''
  // 导入新对账文件后自动同步到企业数据库，避免上下板块数据脱节。
  if (props.store) syncToDb(true)
}

async function ensureEndpoint(matchFn, payload) {
  const found = props.store.endpoints.value.find(matchFn)
  if (found) return found
  return props.store.save(payload)
}

async function clearMonthsForEndpoint(endpoint, months) {
  if (!endpoint) return
  const monthSet = new Set(months)
  const stale = props.store.usage.value.filter(u => u.endpoint_id === endpoint.id && monthSet.has(u.month))
  for (const row of stale) await deleteAiApiUsage(row.id)
}

async function syncToDb(silent = false) {
  if (!data.value || !props.store || syncing.value) return
  if (!props.store.loaded.value) await props.store.load()
  const firstMonth = data.value.rows.at(-1)?.month ? data.value.rows.at(-1).month + '-01' : null
  const months = data.value.rows.map(r => r.month)

  syncing.value = true
  try {
    localStorage.setItem(byokCfgKey, JSON.stringify({ mode: byokMode.value, vertexRatio: Number(vertexRatio.value) || 0 }))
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
    const { usage, topups, byokCombined, byokVertex, byokAzure } = buildOpenRouterSyncPayload(data.value, existingTopups, { vertexRatio: vertexRatio.value })
    if (usage.length) await props.store.saveUsage(target.id, usage, true)
    for (const item of topups) await createAiApiTopup(target.id, item)

    const combinedName = 'OpenRouter BYOK（Vertex / Azure）'
    const vertexName = 'Vertex AI（BYOK · Gemini）'
    const azureName = 'Azure OpenAI（BYOK · GPT）'
    const existingCombined = props.store.endpoints.value.find(e => e.name === combinedName)
    const existingVertex = props.store.endpoints.value.find(e => e.name === vertexName)
    const existingAzure = props.store.endpoints.value.find(e => e.name === azureName)

    if (byokMode.value === 'combined') {
      if (byokCombined.length) {
        const ep = await ensureEndpoint(e => e.name === combinedName, {
          provider: 'OpenRouter', name: combinedName, channel: 'Vertex / Azure', account: '', key_hint: 'BYOK',
          billing_mode: '后付费', currency: 'USD', payment_method: '信用卡', payer_name: '',
          projects: 'Vertex (Gemini)、Azure (GPT)', start_date: firstMonth, end_date: null, status: '使用中',
          notes: 'OpenRouter BYOK 汇总（Google Vertex AI Gemini 系 + Azure OpenAI GPT 系），后付费不扣 OpenRouter 余额'
        })
        await props.store.saveUsage(ep.id, byokCombined, true)
      }
      await clearMonthsForEndpoint(existingVertex, months)
      await clearMonthsForEndpoint(existingAzure, months)
    } else {
      if (byokVertex.length) {
        const ep = await ensureEndpoint(e => e.name === vertexName, {
          provider: 'Google Vertex AI', name: vertexName, channel: '官方', account: '', key_hint: 'BYOK · Gemini',
          billing_mode: '后付费', currency: 'USD', payment_method: 'GCP 结算账号', payer_name: '',
          projects: 'Vertex AI (Gemini)', start_date: firstMonth, end_date: null, status: '使用中',
          notes: '由 OpenRouter BYOK 拆分同步（Gemini 系模型）'
        })
        await props.store.saveUsage(ep.id, byokVertex, true)
      } else await clearMonthsForEndpoint(existingVertex, months)
      if (byokAzure.length) {
        const ep = await ensureEndpoint(e => e.name === azureName, {
          provider: 'Azure OpenAI', name: azureName, channel: '官方', account: '', key_hint: 'BYOK · GPT',
          billing_mode: '后付费', currency: 'USD', payment_method: '信用卡', payer_name: '',
          projects: 'Azure OpenAI (GPT)', start_date: firstMonth, end_date: null, status: '使用中',
          notes: '由 OpenRouter BYOK 拆分同步（GPT 系模型）'
        })
        await props.store.saveUsage(ep.id, byokAzure, true)
      } else await clearMonthsForEndpoint(existingAzure, months)
      await clearMonthsForEndpoint(existingCombined, months)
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
    if (files.length !== 8 || files.some(f => f.size > 512000)) throw new Error('请选择八份不超过 500 KB 的 CSV')
    save(await Promise.all(files.map(f => f.text())))
  } catch (e) { error.value = e.message }
}
</script>

<style scoped>
.statement { background:white; border:1px solid #e2e8f0; border-radius:16px; padding:16px 20px; font-size:13px; color:#475569; font-variant-numeric:tabular-nums; min-width:0; }
header { display:flex; align-items:center; flex-wrap:wrap; gap:12px; }
strong { font-size:16px; color:#172033; }
small { font-size:12px; }
.head-actions { margin-left: auto; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
button,summary { color:#4338ca; cursor:pointer; }
button { border:0; background:#eef2ff; padding:7px 12px; border-radius:8px; }
button.sync-btn { background:#4f46e5; color:#fff; font-weight:600; }
button.sync-btn:disabled { opacity:.6; cursor:not-allowed; }
.metrics { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,255px),1fr)); gap:12px; margin-top:14px; }
.metrics div { background:#f6f8fc; padding:12px 14px; border-radius:10px; font-size:12px; }
b { display:block; font-size:21px; color:#172033; margin:6px 0; }
.metrics div:first-child b { color:#047857; }
p,details { margin:10px 0 0; line-height:1.6; }
p span, [role=alert] { color:#92400e; }
.scroll { overflow:auto; max-height:360px; }
.byok-cfg { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:12px; padding:10px 12px; border-radius:10px; background:#f8fafc; border:1px solid #e2e8f0; font-size:12px; }
.byok-seg { display:inline-flex; padding:2px; border-radius:8px; background:#e2e8f0; }
.byok-seg button { padding:4px 10px; border-radius:6px; background:transparent; color:#475569; font-size:12px; }
.byok-seg button.on { background:#fff; color:#0f172a; font-weight:600; box-shadow:0 1px 2px rgba(15,23,42,.08); }
.ratio { display:inline-flex; align-items:center; gap:6px; color:#334155; }
.ratio-rest { color:#64748b; }
.apply-byok { margin-left:auto; background:#eef2ff; color:#4338ca; font-weight:600; padding:5px 12px; border-radius:8px; }
table { width:100%; border-collapse:collapse; text-align:right; white-space:nowrap; }
td,th,.transaction { padding:6px 10px; border-bottom:1px solid #e2e8f0; }
th { background:#f8fafc; position:sticky; top:0; }
</style>
