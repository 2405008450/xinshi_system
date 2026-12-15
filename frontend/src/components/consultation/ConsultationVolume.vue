<template>
  <section class="consultation-volume">
    <div class="volume-controls">
      <el-radio-group v-model="dayType" aria-label="日期类型">
        <el-radio-button value="all">自然日</el-radio-button>
        <el-radio-button value="workday">工作日</el-radio-button>
        <el-radio-button value="weekend">周末</el-radio-button>
      </el-radio-group>
      <el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期" />
      <el-button type="primary" :loading="loading" @click="refresh">查询</el-button>
      <el-button @click="reset">重置</el-button>
    </div>
    <p class="volume-note">按咨询时间（UTC+8）每日计数，同一客户多次咨询分别计数，无咨询日期显示为 0。工作日指周一至周五，周末指周六、周日，暂不调整法定节假日及调休；未填写咨询时间的记录不计入。默认查看最近 30 天。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <div v-loading="loading">
      <div class="volume-totals">
        <span>咨询总量 <strong>{{ total }}</strong></span>
        <span>{{ typeLabel }}天数 <strong>{{ rows.length }}</strong></span>
        <span>日均咨询量 <strong>{{ rows.length ? (total / rows.length).toFixed(2) : '0.00' }}</strong></span>
      </div>
      <h4>每日咨询量 · {{ typeLabel }}</h4>
      <el-empty v-if="!rows.length" description="当前日期范围内没有符合条件的日期" />
      <div v-else class="volume-chart-scroll">
        <svg :viewBox="`0 0 ${chartWidth} 300`" :style="{minWidth: chartWidth + 'px'}" role="img" :aria-label="`${typeLabel}每日咨询量曲线，共 ${total} 条咨询`">
          <g v-for="tick in ticks" :key="tick.value">
            <line x1="55" :x2="chartWidth - 20" :y1="tick.y" :y2="tick.y" stroke="#e2e8f0" />
            <text x="45" :y="tick.y + 4" text-anchor="end">{{ tick.value }}</text>
          </g>
          <polyline :points="points.map(p => `${p.x},${p.y}`).join(' ')" fill="none" stroke="#334155" stroke-width="2.5" />
          <g v-for="(point, index) in points" :key="point.date">
            <circle :cx="point.x" :cy="point.y" r="4" fill="#334155" tabindex="0" :aria-label="`${point.date}，${point.count} 条咨询`"><title>{{ point.date }} · {{ point.day_type === 'workday' ? '工作日' : '周末' }}：{{ point.count }} 条咨询</title></circle>
            <text v-if="index % labelStep === 0 || index === points.length - 1" :x="point.x" y="275" text-anchor="middle">{{ point.date.slice(5) }}</text>
          </g>
        </svg>
      </div>
      <el-table :data="rows" stripe max-height="380" empty-text="暂无符合条件的日期">
        <el-table-column prop="date" label="日期" min-width="160" />
        <el-table-column label="日期类型" min-width="120"><template #default="{row}">{{ row.day_type === 'workday' ? '工作日' : '周末' }}</template></el-table-column>
        <el-table-column prop="count" label="咨询数量" min-width="120" />
      </el-table>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getConsultationVolume } from '@/api/customerSources'
import { businessDateTimeInputValue } from '@/utils/dateTime'
import { useFilterSession } from '@/composables/useFilterSession'

function defaultRange() {
  const today = businessDateTimeInputValue().slice(0, 10)
  const start = new Date(`${today}T00:00:00Z`)
  start.setUTCDate(start.getUTCDate() - 29)
  return [start.toISOString().slice(0, 10), today]
}
const dayType = ref('all'), dateRange = ref(defaultRange())
useFilterSession('consultation-volume', { dayType, dateRange })
const days = ref([]), loading = ref(false), error = ref('')
const rows = computed(() => days.value.filter(row => dayType.value === 'all' || row.day_type === dayType.value))
const total = computed(() => rows.value.reduce((sum, row) => sum + row.count, 0))
const typeLabel = computed(() => ({all: '自然日', workday: '工作日', weekend: '周末'}[dayType.value]))
const chartWidth = computed(() => Math.max(800, rows.value.length * 18 + 80))
const maximum = computed(() => Math.max(4, Math.ceil(Math.max(0, ...rows.value.map(row => row.count)) / 4) * 4))
const ticks = computed(() => Array.from({length: 5}, (_, i) => ({value: maximum.value * i / 4, y: 245 - i * 55})))
const points = computed(() => rows.value.map((row, index) => ({...row, x: rows.value.length === 1 ? chartWidth.value / 2 : 55 + index * (chartWidth.value - 75) / (rows.value.length - 1), y: 245 - row.count / maximum.value * 220})))
const labelStep = computed(() => Math.max(1, Math.ceil(rows.value.length / Math.max(6, chartWidth.value / 95))))
let controller, sequence = 0
async function refresh() {
  controller?.abort()
  const current = ++sequence
  controller = new AbortController()
  loading.value = true; error.value = ''; days.value = []
  try {
    const range = dateRange.value?.length === 2 ? dateRange.value : defaultRange()
    const result = await getConsultationVolume({start: range[0], end: range[1]}, {signal: controller.signal})
    if (current === sequence) days.value = result.days
  } catch (err) {
    if (current === sequence && err?.code !== 'ERR_CANCELED' && err?.name !== 'AbortError') error.value = typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : '咨询数量加载失败，请点击查询重试'
  } finally { if (current === sequence) loading.value = false }
}
function reset() { dayType.value = 'all'; dateRange.value = defaultRange() }
watch(dateRange, refresh, {immediate: true})
onBeforeUnmount(() => { ++sequence; controller?.abort() })
</script>

<style scoped>
.consultation-volume { min-width: 0; }
.volume-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.volume-controls :deep(.el-date-editor) { max-width: 100%; flex: 0 1 350px; }
.volume-note { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.8; }
.volume-totals { display: flex; flex-wrap: wrap; gap: 28px; margin: 24px 0; }
.volume-totals strong { margin-left: 10px; font-size: 26px; }
.volume-chart-scroll { overflow-x: auto; border: 1px solid var(--el-border-color-light); border-radius: 8px; margin-bottom: 20px; }
svg { display: block; width: 100%; height: 300px; }
svg text { font-size: 12px; fill: #64748b; }
circle:focus { stroke: #2563eb; stroke-width: 3; outline: none; }
</style>
