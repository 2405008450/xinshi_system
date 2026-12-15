<template>
  <section class="idle-statistics">
    <div class="idle-statistics-filters">
      <el-radio-group v-model="period" :aria-label="title + '周期'" @change="query">
        <el-radio-button value="day">每日</el-radio-button>
        <el-radio-button value="week">每周</el-radio-button>
        <el-radio-button value="month">每月</el-radio-button>
      </el-radio-group>
      <el-date-picker v-model="anchor" :type="period === 'month' ? 'month' : 'date'" value-format="YYYY-MM-DD"
        :clearable="false" :aria-label="title + '日期'" @change="query" />
      <el-radio-group v-model="sortScope" aria-label="排序范围" @change="query">
        <el-radio-button value="department">部门内排序</el-radio-button>
        <el-radio-button value="all">不分部门排序</el-radio-button>
      </el-radio-group>
      <el-select v-if="overtime" v-model="metric" aria-label="排序指标" style="width: 166px" @change="changeMetric">
        <el-option label="日均任务加班" value="task" />
        <el-option label="日均打卡加班" value="clock" />
        <el-option label="日均休息时间" value="idle" />
      </el-select>
      <el-select v-model="averageOrder" aria-label="日均排序方向" style="width: 168px" @change="query">
        <el-option label="默认排序" value="default" />
        <el-option label="日均从高到低" value="desc" />
        <el-option label="日均从低到高" value="asc" />
      </el-select>
      <el-button @click="resetRememberedFilters(); query()">重置</el-button>
      <el-button @click="load">刷新统计</el-button>
      <span v-if="result">{{ result.date_from }} 至 {{ result.date_to }}</span>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-if="overtime" class="overtime-rules">
      <span>任务加班 = 已确认任务耗时 − 标准工时</span>
      <span>打卡加班 = 打卡时长 − 90 分钟 + 中午加班 − 晚餐 − 标准工时</span>
      <span>周一至周五 8 小时，周六日 7 小时，每天最低计 0 分钟。</span>
    </div>
    <DepartmentPagedList :items="result?.items || []" :grouped="sortScope === 'department'" server v-model:page="page" v-model:page-size="pageSize" :total="result?.total || 0" @change="load"><template #default="{ rows: departmentRows }"><el-table v-loading="loading" :data="departmentRows" border empty-text="暂无有权查看的人员">
      <el-table-column prop="name" label="姓名" min-width="120" />
      <el-table-column v-if="sortScope === 'all'" prop="department_name" label="部门" min-width="120" />
      <template v-if="overtime">
        <el-table-column v-for="column in overtimeColumns" :key="column.key" :label="column.label" :width="column.days ? 140 : 160" align="right">
          <template #default="{ row }"><strong>{{ column.days ? row[column.key] + ' 天' : overtimeMinutes(row[column.key]) }}</strong></template>
        </el-table-column>
  <el-table-column label="日均休息时间" width="135" align="right">
    <template #default="{ row }">{{ overtimeMinutes(row.average_idle_minutes) }}</template>
  </el-table-column>
  <el-table-column label="每日明细（分钟）" min-width="380">
    <template #default="{ row }">
      <div class="overtime-days">
        <div v-for="day in row.days" :key="day.date">
          <strong>{{ day.date }}</strong> · 标准 {{ day.standard_minutes }}
          <div>任务 {{ overtimeValue(day.task_minutes) }} · 加班 {{ overtimeValue(day.task_overtime) }}</div>
          <template v-if="day.clock_minutes != null">
            <div>打卡 {{ overtimeValue(day.clock_minutes) }} · 午间加班 {{ overtimeValue(day.lunch_minutes) }} · 晚餐 {{ day.dinner_minutes ?? '未登记' }}</div>
            <div>净工时 {{ overtimeValue(day.net_minutes) }} · 加班 {{ overtimeValue(day.clock_overtime) }}</div>
          </template>
          <span v-else>无完整打卡</span>
        </div>
        <span v-if="!row.days.length">暂无记录</span>
      </div>
    </template>
  </el-table-column>
</template>
      <template v-else>
        <el-table-column label="日均休息时间" width="150">
          <template #default="{ row }">
            <strong>{{ row.average_idle_minutes == null ? '—' : Number(row.average_idle_minutes).toFixed(2) + ' 分钟' }}</strong>
          </template>
        </el-table-column>
        <el-table-column prop="declared_count" label="已填工作日数" width="125" />
        <el-table-column :label="period === 'day' ? '当日休息时间' : period === 'week' ? '每周休息合计' : '每月休息合计'" min-width="160">
          <template #default="{ row }">
            <strong :class="{ 'idle-danger': period === 'day' && row.idle_minutes > 60 }">
              {{ row.idle_minutes == null ? '暂无已填数据' : row.idle_minutes + ' 分钟' }}
            </strong>
          </template>
        </el-table-column>
        <el-table-column prop="report_count" label="已确认报告数" width="125" />
        <el-table-column label="缺少休息数据" width="125">
          <template #default="{ row }">{{ row.missing_idle_count }} 份</template>
        </el-table-column>
        <el-table-column label="每日超过60分钟" width="155">
          <template #default="{ row }">
            <el-tag v-if="row.over_limit_days" type="danger">{{ row.over_limit_days }} 天超过60分钟</el-tag>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="每日明细" min-width="300">
          <template #default="{ row }">
            <div class="idle-daily-details">
              <span v-for="day in row.days" :key="day.date" :class="{ 'idle-danger': day.over_limit }">
                {{ day.date }} · {{ day.idle_minutes == null ? '未填写' : day.idle_minutes + '分钟' }}
                <b v-if="day.over_limit">超过60分钟</b>
              </span>
            </div>
          </template>
        </el-table-column>
      </template>
    </el-table></template></DepartmentPagedList>

    <p v-if="result" class="idle-basis">{{ result.basis }}</p>
  </section>
</template>

<script setup>
import { useFilterSession, useFilterSessionReset } from '@/composables/useFilterSession'
const overtimeColumns = [
  { key: 'task_minutes', label: '任务加班合计' },
  { key: 'average_task_minutes', label: '日均任务加班' },
  { key: 'task_days', label: '任务有效天数', days: true },
  { key: 'clock_minutes', label: '打卡加班合计' },
  { key: 'average_clock_minutes', label: '日均打卡加班' },
  { key: 'clock_days', label: '打卡有效天数', days: true },
]
const overtimeValue = value => value == null ? '—' : Number(value.toFixed(2))
const overtimeMinutes = value => value == null ? '—' : overtimeValue(value) + ' 分钟'


import DepartmentPagedList from '@/components/common/DepartmentPagedList.vue'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getReportIdleStatistics, getReportOvertimeStatistics } from '@/api/tasks'
import { reportBusinessDate } from '@/utils/workReportForm'
import { subscribe } from '@/utils/realtimeSocket'

const props = defineProps({ departmentId: String, keyword: String, senderId: String, overtime: Boolean })
const title = props.overtime ? '加班时间统计' : '休息时间统计'
const fetchStatistics = props.overtime ? getReportOvertimeStatistics : getReportIdleStatistics
const scope = props.overtime ? 'work-report-overtime' : 'views/schedule/components/ReportIdleStatistics.vue'
const resetRememberedFilters = useFilterSessionReset(scope)
const period = ref('day')
const sortScope = ref('department')
const averageOrder = ref('default')
const metric = ref('task')
const anchor = ref(reportBusinessDate())
const page = ref(1)
const pageSize = ref(20)
useFilterSession(scope, { period, sortScope, averageOrder, metric, anchor, page, pageSize })

function changeMetric() {
  if (averageOrder.value === 'default') averageOrder.value = 'desc'
  query()
}

const result = ref(null)
const loading = ref(false)
const error = ref('')
let controller, sequence = 0

async function load() {
  if (!anchor.value) return
  controller?.abort()
  controller = new AbortController()
  const current = ++sequence
  loading.value = true
  error.value = ''
  try {
    const data = await fetchStatistics({
      metric: props.overtime ? metric.value : undefined,
      anchor: anchor.value, period: period.value, department_id: props.departmentId || undefined,
      keyword: props.keyword || undefined, sender_id: props.senderId || undefined,
      page: page.value, page_size: pageSize.value,
      sort_scope: sortScope.value, average_order: averageOrder.value,
    }, { signal: controller.signal })
    if (current === sequence) result.value = data
  } catch (reason) {
    if (current === sequence && reason.code !== 'ERR_CANCELED') {
      result.value = null
      error.value = reason.detail || '读取' + title + '失败'
    }
  } finally {
    if (current === sequence) loading.value = false
  }
}
function query() { page.value = 1; return load() }
watch(() => [props.departmentId, props.keyword, props.senderId], query)
const stopUpdates = subscribe('daily_report_updated', load)
const stopClockUpdates = props.overtime ? subscribe('attendance_clock_changed', load) : null
onMounted(() => {
  load()
  if (props.overtime) window.addEventListener('attendance-clock-changed', load)
  window.addEventListener('work-report-lunch-changed', load)
  window.addEventListener('focus', load)
})
onBeforeUnmount(() => {
  stopUpdates()
  stopClockUpdates?.()
  window.removeEventListener('attendance-clock-changed', load)
  sequence++
  controller?.abort()
  window.removeEventListener('work-report-lunch-changed', load)
  window.removeEventListener('focus', load)
})
</script>

<style scoped>
.overtime-days { max-height: 160px; overflow-y: auto; line-height: 1.6; }
.overtime-days > div + div { border-top: 1px solid var(--el-border-color-lighter); margin-top: 6px; padding-top: 6px; }
.overtime-rules { display: flex; gap: 6px 20px; flex-wrap: wrap; font-size: 13px; color: var(--el-text-color-regular); }
.idle-statistics { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
.idle-statistics-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.idle-statistics-filters .el-date-editor { width: 180px; max-width: 100%; }
.idle-danger { color: #b91c1c; font-weight: 700; }
.idle-daily-details { display: flex; flex-wrap: wrap; gap: 6px 16px; max-height: 160px; overflow-y: auto; }
.idle-daily-details span { display: inline-block; }
.idle-basis { margin: 0; color: var(--el-text-color-secondary); font-size: 12px; }
</style>
