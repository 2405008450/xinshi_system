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
      <p>粘贴八份基础 CSV，或单独粘贴两份 BYOK 模型 CSV 更新本机明细。各表间留一个空行。</p>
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
      <p>平台扣款计入「OpenRouter 平台」（扣预充值余额），BYOK 计入后付费供应商接口（Google、Azure 等，不扣 OpenRouter 余额），Token 仅挂在平台侧避免翻倍。<span v-if="data.difference">官网余额与充值减额度消耗的差额为 {{ usd(data.difference) }}，待核对。</span></p>
      <section v-if="data.models" class="split-panel">
        <header>
          <strong>BYOK 供应商与模型</strong>
          <select v-model="period" aria-label="BYOK 统计月份">
            <option value="">全部月份</option>
            <option v-for="r in data.rows" :key="r.month">{{ r.month }}</option>
          </select>
        </header>
        <p>Google 合并 Vertex AI 和 AI Studio 的 Gemini 模型，GPT 归入 Azure。下列金额已包含在 BYOK 合计中。模型明细保存在本机。</p>
        <div class="metrics">
          <details v-for="g in groups" :key="g.name">
            <summary>{{ g.name }} · {{ num(g.requests) }} 次<b :title="usdExact(g.amount)">{{ usd(g.amount) }}</b>查看模型明细</summary>
            <div class="scroll">
              <div class="model" v-for="m in g.models" :key="m.name">
                <span>{{ m.name }}</span><span :title="usdExact(m.amount)">{{ usd(m.amount) }} · {{ num(m.requests) }} 次</span>
              </div>
            </div>
          </details>
        </div>
      </section>
      <p v-else>尚未导入 BYOK 模型明细。请补充按 Model 分组的 BYOK Usage 和 BYOK Requests 两份 CSV。</p>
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
      <p>另备两份 CSV，余额表头为 as_of,balance_usd，充值表头为 date,source_time,topup_usd。日期为 YYYY-MM-DD，时间为 HH:mm。可再导入同区间 Monthly、Model 的 BYOK Usage 和 BYOK Requests。模型金额和请求数须逐月匹配。</p>
    </details>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { createAiApiTopup } from '@/api/aiSubscriptions'
import { DEFAULT_FX_RATES, convertAmount } from './aiUsage'
import { buildOpenRouterSyncPayload, readStatement, readByokModels, groupByok, loadOpenRouterSnapshot } from './openRouterStatement'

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
} catch { error.value = '本机对账数据无法读取，请重新导入。' }

function importText() {
  try {
    save(draft.value.trim().split(/\r?\n(?:[ \t]*\r?\n)+/))
    draft.value = ''
    pastePanel.value.open = false
  } catch (e) { error.value = e.message }
}

function save(contents) {
  if (!owner || owner !== localStorage.getItem('user_id')) throw new Error('请重新登录后导入')
  const detailsOnly = contents.length === 2
  const files = detailsOnly ? [...(JSON.parse(localStorage.getItem(key) || '[]')).slice(0,8), ...contents] : contents
  const next = readStatement(files.slice(0,8))
  if (files.length !== 8) next.models = readByokModels(next, files.slice(8))
  localStorage.setItem(key, JSON.stringify(files))
  period.value = ''
  data.value = next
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
    const legacyIds = props.store.endpoints.value.filter(e => ['Vertex AI（BYOK · Gemini）','Azure OpenAI（BYOK · GPT）'].includes(e.name)).map(e => e.id)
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
.split-panel { margin-top:16px; padding-top:14px; border-top:1px solid #e2e8f0; }
.split-panel details { margin:0; }
.split-panel select { border:1px solid #cbd5e1; border-radius:6px; padding:5px; background:white; }
.metrics .model { display:flex; gap:8px; justify-content:space-between; flex-wrap:wrap; padding:6px 0; border-bottom:1px solid #e2e8f0; }
.metrics .scroll { padding:0; margin-top:6px; }
table { width:100%; border-collapse:collapse; text-align:right; white-space:nowrap; }
td,th,.transaction { padding:6px 10px; border-bottom:1px solid #e2e8f0; }
th { background:#f8fafc; position:sticky; top:0; }
</style>
