<template>
  <div class="rep">
    <div v-if="store.error.value" class="err"><span>{{ store.error.value }}</span><button type="button" @click="store.load()">重试</button></div>
    <div v-if="unsyncedOpenRouter" class="sync-tip">
      <span>检测到本地有 <b>OpenRouter 对账数据</b>（共 {{ unsyncedOpenRouter.months }} 个月）尚未同步到数据库，因此当前「API 用量」未包含该部分费用。</span>
      <button type="button" @click="$emit('goto-apis')">前往「API 接口与用量」同步 →</button>
    </div>

    <section class="card bar">
      <div class="seg">
        <button v-for="r in ranges" :key="r.value" type="button" :class="{ on: store.range.value === r.value }" @click="store.range.value = r.value">{{ r.label }}</button>
      </div>
      <div v-if="!store.convertAll.value && store.currencies.value.length > 1" class="seg">
        <button v-for="c in store.currencies.value" :key="c" type="button" :class="{ on: store.currency.value === c }" @click="store.currency.value = c">{{ c }}</button>
      </div>
      <span class="scope">
        <template v-if="r.first">统计 {{ r.first }} ~ {{ now }}，共 {{ r.span }} 个月（{{ r.paidMonths }} 个月有支出）</template>
        <template v-else>{{ store.loading.value ? '正在读取…' : '该范围内还没有费用记录' }}</template>
        <em v-if="r.convertAll" class="other">已按设定汇率折算为 {{ cur }}</em>
        <em v-for="o in r.otherCurrencies" :key="o.currency" class="other">另有 {{ money(o.amount, o.currency) }}</em>
      </span>
      <button type="button" class="btn-line" :disabled="!r.months.length" @click="exportCsv">导出月度汇总 CSV</button>
    </section>

    <div class="grid">
      <!-- 指标 -->
      <section class="card">
        <header class="head"><h3>成本指标</h3><p>订阅账单已扣除折算退款，API 为月度用量费用</p></header>
        <dl class="metrics">
          <div class="hl"><dt>{{ rangeLabel }}累计</dt><dd>{{ money(r.total, cur) }}</dd></div>
          <div><dt>月均成本</dt><dd>{{ r.avgMonthly == null ? '—' : money(r.avgMonthly, cur) }}</dd><small>累计 ÷ {{ r.span }} 个月（自首笔支出起）</small></div>
          <div><dt>有支出月份月均</dt><dd>{{ r.avgPaidMonth == null ? '—' : money(r.avgPaidMonth, cur) }}</dd><small>不计断订、无支出的月份</small></div>
          <div><dt>近 3 个完整月月均</dt><dd>{{ r.last3Avg == null ? '—' : money(r.last3Avg, cur) }}</dd><small>不含本月，反映当前花费水平</small></div>
          <div><dt>年化预估</dt><dd>{{ r.annualized == null ? '—' : money(r.annualized, cur) }}</dd><small>近 3 个月月均 × 12</small></div>
          <div><dt>本月已产生</dt><dd>{{ money(r.current, cur) }}</dd><small v-if="r.last3Avg">{{ r.current >= r.last3Avg ? '高于' : '低于' }}近 3 月月均 {{ pctDiff(r.current, r.last3Avg) }}</small></div>
          <div><dt>峰值月份</dt><dd>{{ r.peak ? money(r.peak.total, cur) : '—' }}</dd><small v-if="r.peak">{{ r.peak.month }}</small></div>
        </dl>
      </section>

      <!-- 构成 + 累计曲线 -->
      <section class="card span-2">
        <header class="head"><h3>费用构成与累计走势</h3><p>柱为每月支出，折线为累计金额</p></header>
        <div class="compose">
          <div class="cbar">
            <i class="c-sub" :style="{ flexGrow: r.bySource.sub }"></i>
            <i class="c-api" :style="{ flexGrow: r.bySource.api }"></i>
          </div>
          <ul class="clegend">
            <li><i class="c-sub"></i>订阅<b>{{ money(r.bySource.sub, cur) }}</b></li>
            <li><i class="c-ref"></i>折算退款<b>{{ money(r.bySource.refund, cur) }}</b></li>
            <li><i class="c-api"></i>API 用量<b>{{ money(r.bySource.api, cur) }}</b></li>
          </ul>
        </div>
        <div v-if="r.months.length" class="chart">
          <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" class="svg">
            <g v-for="(m, i) in r.months" :key="m.month">
              <rect :x="x(i) - barW / 2" :y="yBar(Math.max(0, m.total))" :width="barW" :height="H - PAD - yBar(Math.max(0, m.total))" rx="3" class="col" :class="{ now: m.month === now }"><title>{{ m.month }}：{{ money(m.total, cur) }}</title></rect>
            </g>
            <polyline :points="linePoints" class="line" />
            <circle v-for="(m, i) in r.months" :key="'c' + m.month" :cx="x(i)" :cy="yLine(m.cumulative)" r="3" class="dot"><title>{{ m.month }} 累计 {{ money(m.cumulative, cur) }}</title></circle>
          </svg>
          <div class="xlabels"><span v-for="(m, i) in r.months" :key="m.month" :style="{ left: (100 * x(i) / W) + '%' }">{{ labelOf(m.month, i) }}</span></div>
        </div>
        <div v-else class="mini-empty">暂无数据</div>
      </section>
    </div>

    <!-- 月度明细 -->
    <section class="card">
      <header class="head"><h3>月度汇总</h3><p>按香港时间自然月；没有支出的月份显示为 0，便于看出断订</p></header>
      <div class="tbl-wrap">
        <table class="tbl">
          <thead><tr><th>月份</th><th class="n">订阅</th><th class="n">折算退款</th><th class="n">API 用量</th><th class="n">当月合计</th><th class="w">占比</th><th class="n">累计</th></tr></thead>
          <tbody>
            <tr v-for="m in [...r.months].reverse()" :key="m.month" :class="{ zero: !m.total, now: m.month === now }">
              <td>{{ m.month }}<span v-if="m.month === now" class="badge">本月</span></td>
              <td class="n">{{ m.sub ? money(m.sub, cur) : '—' }}</td>
              <td class="n refund">{{ m.refund ? money(m.refund, cur) : '—' }}</td>
              <td class="n">{{ m.api ? money(m.api, cur) : '—' }}</td>
              <td class="n"><b>{{ money(m.total, cur) }}</b></td>
              <td class="w"><div class="meter"><i :style="{ width: share(m.total, r.peak?.total) }"></i></div></td>
              <td class="n muted">{{ money(m.cumulative, cur) }}</td>
            </tr>
          </tbody>
          <tfoot v-if="r.months.length"><tr><td>合计</td><td class="n">{{ money(r.bySource.sub, cur) }}</td><td class="n refund">{{ money(r.bySource.refund, cur) }}</td><td class="n">{{ money(r.bySource.api, cur) }}</td><td class="n"><b>{{ money(r.total, cur) }}</b></td><td></td><td></td></tr></tfoot>
        </table>
      </div>
    </section>

    <div class="grid">
      <section v-for="g in groups" :key="g.title" class="card">
        <header class="head"><h3>{{ g.title }}</h3><p>{{ g.hint }}</p></header>
        <ul v-if="g.rows.length" class="share">
          <li v-for="row in g.rows" :key="row.key" :style="{ '--c': g.color(row.key) }">
            <div class="sl"><span><i></i>{{ row.key }}</span><b>{{ money(row.total, cur) }}</b></div>
            <div class="meter"><i :style="{ width: share(row.total, g.rows[0].total) }"></i></div>
            <small>占 {{ pct(row.total, r.total) }} · {{ row.monthCount }} 个月有支出</small>
          </li>
        </ul>
        <div v-else class="mini-empty">{{ g.empty }}</div>
      </section>
    </div>

    <section class="card">
      <header class="head"><h3>账号 / 接口明细</h3><p>月均 = 累计 ÷ 首末月份跨度（含中间未扣费月份）</p></header>
      <div class="tbl-wrap">
        <table class="tbl">
          <thead><tr><th>名称</th><th>类型</th><th>服务商</th><th>首次 ~ 最近</th><th class="n">计费月数</th><th class="n">累计</th><th class="n">月均</th><th class="w">占比</th></tr></thead>
          <tbody>
            <tr v-for="it in r.byItem" :key="it.key">
              <td><b>{{ it.name }}</b><small v-if="it.account" class="acc">{{ it.account }}</small></td>
              <td><span class="tag" :class="it.source === 'API' ? 'api' : 'sub'">{{ it.source }}</span></td>
              <td><i class="pdot" :style="{ background: providerColor(it.provider) }"></i>{{ it.provider }}</td>
              <td>{{ it.first }} ~ {{ it.last }}</td>
              <td class="n">{{ it.monthCount }}</td>
              <td class="n"><b>{{ money(it.total, cur) }}</b></td>
              <td class="n">{{ money(it.avg, cur) }}</td>
              <td class="w"><div class="meter"><i :style="{ width: share(it.total, r.byItem[0]?.total) }"></i></div></td>
            </tr>
            <tr v-if="!r.byItem.length"><td colspan="8" class="empty-row">暂无数据</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { money, providerColor } from './aiUsage'
import { reportCsv } from './aiReport'
import { readStatement } from './openRouterStatement'

const props = defineProps({ store: { type: Object, required: true }, now: { type: String, required: true }, syncTick: { type: Number, default: 0 } })
defineEmits(['goto-apis'])
const store = props.store

const unsyncedOpenRouter = computed(() => {
  void props.syncTick
  try {
    const owner = localStorage.getItem('user_id')
    if (!owner || localStorage.getItem('xinshi.openrouter.synced.v1.' + owner)) return null
    const saved = localStorage.getItem('xinshi.openrouter.statement.v1.' + owner)
    if (!saved) return null
    const parsed = readStatement(JSON.parse(saved))
    return { months: parsed.rows.length }
  } catch { return null }
})
const r = computed(() => store.report.value)
const cur = computed(() => r.value.currency)
const ranges = [{ value: 'all', label: '全部' }, { value: 'year', label: '今年' }, { value: '12m', label: '近 12 个月' }]
const rangeLabel = computed(() => ({ all: '截至目前', year: '今年', '12m': '近 12 个月' })[store.range.value])
const pct = (v, base) => base ? (100 * v / base).toFixed(1) + '%' : '—'
const share = (v, base) => base > 0 && v > 0 ? Math.max(2, 100 * v / base) + '%' : '0%'
const pctDiff = (a, b) => b ? Math.abs(100 * (a - b) / b).toFixed(0) + '%' : ''
const palette = ['#6366f1', '#0ea5e9', '#f59e0b', '#ec4899', '#14b8a6', '#84cc16', '#8b5cf6']
const hashColor = k => { let h = 0; for (const ch of k) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return palette[h % palette.length] }

const groups = computed(() => [
  { title: '按服务商', hint: '订阅与 API 合并', rows: r.value.byProvider, color: providerColor, empty: '暂无数据' },
  { title: '按付款人', hint: '订阅账号与 API 接口登记的付款人', rows: r.value.byPayer, color: hashColor, empty: '暂无数据' },
  { title: '按项目（API）', hint: 'API 用量中登记的项目', rows: r.value.byProject, color: hashColor, empty: '还没有 API 用量' }
])

// 图表
const W = 720, H = 220, PAD = 18
const n = computed(() => r.value.months.length)
const barW = computed(() => Math.max(4, Math.min(36, (W - PAD * 2) / Math.max(1, n.value) * 0.55)))
const x = i => n.value <= 1 ? W / 2 : PAD + barW.value / 2 + i * ((W - PAD * 2 - barW.value) / (n.value - 1))
const maxBar = computed(() => Math.max(1, ...r.value.months.map(m => m.total)))
const maxLine = computed(() => Math.max(1, ...r.value.months.map(m => m.cumulative)))
const yBar = v => H - PAD - (H - PAD * 2) * 0.62 * v / maxBar.value
const yLine = v => H - PAD - (H - PAD * 2) * v / maxLine.value
const linePoints = computed(() => r.value.months.map((m, i) => `${x(i)},${yLine(m.cumulative)}`).join(' '))
const labelOf = (m, i) => {
  const step = Math.ceil(n.value / 12)
  if (i % step && i !== n.value - 1) return ''
  return m.endsWith('-01') || i === 0 ? `${m.slice(2, 4)}/${Number(m.slice(5))}` : `${Number(m.slice(5))}月`
}

function exportCsv() {
  const blob = new Blob([reportCsv(r.value)], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `AI费用月度汇总_${r.value.currency}_${r.value.first || props.now}~${props.now}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
</script>

<style scoped>
.rep { --ink: #0b1020; --ink-2: #334155; --mute: #64748b; --line: #e7eaf0; --bg: #f6f7fb; display: flex; flex-direction: column; gap: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }
button { font: inherit; cursor: pointer; }
h3, p { margin: 0; }
.err { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-radius: 12px; background: #fef2f2; color: #b91c1c; font-size: 13px; }
.err button { margin-left: auto; border: 0; background: #b91c1c; color: #fff; border-radius: 8px; padding: 4px 12px; }
.sync-tip { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 16px; border-radius: 12px; background: #fffbeb; border: 1px solid #fde68a; color: #92400e; font-size: 13px; }
.sync-tip button { margin-left: auto; border: 0; background: #d97706; color: #fff; border-radius: 8px; padding: 5px 12px; font-size: 12px; font-weight: 600; }
.card { min-width: 0; padding: 20px; border-radius: 18px; background: #fff; border: 1px solid var(--line); box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 14px 18px; }
.scope { flex: 1; font-size: 13px; color: var(--ink-2); }
.other { margin-left: 10px; font-style: normal; font-size: 12px; color: var(--mute); }
.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--bg); }
.seg button { border: 0; background: transparent; padding: 5px 12px; border-radius: 8px; font-size: 13px; color: var(--mute); }
.seg button.on { background: #fff; color: var(--ink); font-weight: 600; box-shadow: 0 1px 3px rgba(15,23,42,.1); }
.btn-line { height: 32px; padding: 0 14px; border-radius: 10px; border: 1px solid var(--line); background: #fff; color: var(--ink-2); font-size: 13px; font-weight: 600; }
.btn-line:hover:not(:disabled) { border-color: #a5b4fc; color: #4338ca; }
.btn-line:disabled { opacity: .5; cursor: not-allowed; }
.grid { display: grid; gap: 16px; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: start; }
.span-2 { grid-column: span 2; }
.head { margin-bottom: 14px; }
.head h3 { font-size: 16px; font-weight: 650; }
.head p { margin-top: 4px; font-size: 12px; color: var(--mute); }
.mini-empty { padding: 30px 0; text-align: center; color: #94a3b8; font-size: 13px; background: #fafbfd; border-radius: 12px; }

.metrics { margin: 0; display: flex; flex-direction: column; gap: 2px; }
.metrics > div { display: grid; grid-template-columns: 1fr auto; align-items: baseline; gap: 2px 10px; padding: 9px 10px; border-radius: 10px; }
.metrics > div:hover { background: var(--bg); }
.metrics dt { font-size: 13px; color: var(--ink-2); }
.metrics dd { margin: 0; font-size: 16px; font-weight: 700; text-align: right; }
.metrics small { grid-column: 1 / -1; font-size: 11px; color: var(--mute); }
.metrics .hl { background: linear-gradient(135deg, #eef2ff, #ecfeff); }
.metrics .hl dd { font-size: 24px; color: #3730a3; }

.compose { display: flex; align-items: center; gap: 18px; flex-wrap: wrap; margin-bottom: 14px; }
.cbar { flex: 1; min-width: 200px; display: flex; gap: 3px; height: 12px; border-radius: 8px; overflow: hidden; background: #f1f3f8; }
.cbar i { flex-basis: 0; min-width: 2px; }
.c-sub { background: #10b981; } .c-api { background: #6366f1; } .c-ref { background: #f59e0b; }
.clegend { list-style: none; margin: 0; padding: 0; display: flex; gap: 16px; flex-wrap: wrap; font-size: 12px; color: var(--mute); }
.clegend li { display: inline-flex; align-items: center; gap: 6px; }
.clegend i { width: 10px; height: 10px; border-radius: 3px; }
.clegend b { margin-left: 4px; color: var(--ink); }
.chart { position: relative; }
.svg { width: 100%; height: 220px; display: block; }
.col { fill: #a7f3d0; } .col.now { fill: #34d399; }
.col:hover { fill: #10b981; }
.line { fill: none; stroke: #6366f1; stroke-width: 2; vector-effect: non-scaling-stroke; }
.dot { fill: #fff; stroke: #6366f1; stroke-width: 2; vector-effect: non-scaling-stroke; }
.xlabels { position: relative; height: 18px; }
.xlabels span { position: absolute; transform: translateX(-50%); font-size: 11px; color: var(--mute); white-space: nowrap; }

.tbl-wrap { overflow-x: auto; }
.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.tbl th { text-align: left; font-weight: 600; font-size: 12px; color: var(--mute); padding: 8px 10px; border-bottom: 1px solid var(--line); white-space: nowrap; background: #fafbfd; }
.tbl td { padding: 9px 10px; border-bottom: 1px solid #f1f3f8; white-space: nowrap; }
.tbl tr:hover td { background: #fafbff; }
.tbl tr.zero td { color: #94a3b8; }
.tbl tr.now td { background: #f5f7ff; }
.tbl tfoot td { border-top: 1px solid var(--line); border-bottom: 0; font-weight: 600; background: #fafbfd; }
.n { text-align: right !important; }
.w { width: 18%; min-width: 100px; }
.refund { color: #b45309; }
.muted { color: var(--mute); }
.badge { margin-left: 6px; padding: 1px 6px; border-radius: 4px; font-size: 11px; color: #4338ca; background: #eef2ff; }
.acc { display: block; font-size: 11px; color: var(--mute); font-family: ui-monospace, Consolas, monospace; }
.tag { padding: 1px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.tag.sub { color: #7c3aed; background: #f5f3ff; } .tag.api { color: #0369a1; background: #e0f2fe; }
.pdot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
.empty-row { text-align: center; color: #94a3b8; padding: 24px; }
.meter { height: 6px; border-radius: 6px; background: #f1f3f8; overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, #818cf8, #4f46e5); }

.share { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
.share li { --c: #6366f1; display: flex; flex-direction: column; gap: 5px; }
.sl { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.sl span { display: inline-flex; align-items: center; gap: 6px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sl i { width: 8px; height: 8px; border-radius: 50%; background: var(--c); flex: none; }
.share .meter i { background: var(--c); }
.share small { font-size: 11px; color: var(--mute); }
@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr); } .span-2 { grid-column: auto; } }
</style>
