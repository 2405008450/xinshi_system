<template>
  <section class="clock-records">
    <div class="clock-records__toolbar">
      <el-radio-group v-model="queryMode" aria-label="打卡查询方式" @change="onModeChange">
        <el-radio-button value="day">按单日查询</el-radio-button>
        <el-radio-button value="range">按日期范围</el-radio-button>
      </el-radio-group>

      <el-date-picker
        v-if="queryMode === 'day'"
        v-model="selectedDay"
        type="date"
        value-format="YYYY-MM-DD"
        format="YYYY-MM-DD"
        :clearable="false"
        placeholder="选择日期"
        aria-label="查询打卡日期"
        class="clock-records__date-picker"
        @change="query"
      />
      <el-date-picker
        v-else
        v-model="dateRange"
        type="daterange"
        value-format="YYYY-MM-DD"
        format="YYYY-MM-DD"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        :clearable="false"
        aria-label="查询打卡日期范围"
        class="clock-records__range-picker"
        @change="query"
      />

      <div class="clock-records__actions">
        <el-button type="primary" :loading="loading" @click="query">查询</el-button>
        <el-button :disabled="loading" @click="reset">重置</el-button>
      </div>

      <div class="clock-records__shortcuts">
        <el-button size="small" :disabled="loading" @click="applyPreset('today')">今天</el-button>
        <el-button size="small" :disabled="loading" @click="applyPreset('yesterday')">昨天</el-button>
        <el-button size="small" :disabled="loading" @click="applyPreset('last7')">近7天</el-button>
        <el-button size="small" :disabled="loading" @click="applyPreset('thisMonth')">本月</el-button>
      </div>
    </div>

    <p v-if="rangeSummary" class="clock-records__note">
      当前查询：{{ rangeSummary }}（按 UTC+8 香港时间展示上下班打卡时间点；多段班次将逐段列出）
    </p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" class="clock-records__alert" />

    <el-table
      :data="records"
      border
      v-loading="loading"
      empty-text="所选日期暂无打卡记录"
      class="clock-records__table"
    >
      <el-table-column prop="day" label="日期" width="115" />
      <el-table-column label="班次" min-width="160">
        <template #default="{ row }">
          <div>{{ row.shift?.label || '-' }}</div>
          <div v-if="row.shift?.periods?.length" class="clock-records__sub">{{ row.shift.periods.join(' / ') }}</div>
          <el-tag v-if="row.leave_minutes" size="small" type="warning">请假 {{ durationLabel(row.leave_minutes) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="上班打卡" min-width="210">
        <template #default="{ row }">
          <template v-if="clockRecordPunches(row).length">
            <div v-for="punch in clockRecordPunches(row)" :key="`in-${punch.key}`" class="clock-records__punch-line">
              <el-tag v-if="punch.label" size="small" type="info">{{ punch.label }}</el-tag>
              <span>{{ formatBusinessDateTime(punch.check_in) }}</span>
            </div>
          </template>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="下班打卡" min-width="210">
        <template #default="{ row }">
          <template v-if="clockRecordPunches(row).length">
            <div v-for="punch in clockRecordPunches(row)" :key="`out-${punch.key}`" class="clock-records__punch-line">
              <el-tag v-if="punch.label" size="small" type="info">{{ punch.label }}</el-tag>
              <span>{{ punch.check_out ? formatBusinessDateTime(punch.check_out) : '未签退' }}</span>
            </div>
          </template>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="迟到" width="110">
        <template #default="{ row }">{{ durationLabel(row.late_minutes) }}</template>
      </el-table-column>
      <el-table-column label="加班" width="115">
        <template #default="{ row }">{{ row.check_out ? durationLabel(row.overtime_minutes) : (clockRecordPunches(row).length ? '待下班打卡' : '-') }}</template>
      </el-table-column>
      <el-table-column label="详情" fixed="right" width="100">
        <template #default="{ row }">
          <AttendanceRecordDetailPopover :row="row" @adjust-breakfast="$emit('adjust-breakfast', $event)" />
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-if="total > pageSize"
      v-model:current-page="page"
      v-model:page-size="pageSize"
      :page-sizes="[10, 20, 50]"
      :total="total"
      layout="total, sizes, prev, pager, next"
      class="clock-records__pagination"
      @current-change="load"
      @size-change="onSizeChange"
    />
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getAttendanceReport } from '@/api/attendance'
import { formatBusinessDateTime } from '@/utils/dateTime'
import { durationLabel } from '@/utils/attendance'
import {
  buildClockQueryParams,
  clockRecordPunches,
  currentBusinessDate,
  presetClockDateRange,
} from '@/utils/attendanceClockQuery'
import { shiftBusinessDate } from '@/utils/monthlyShift'
import { useFilterSession } from '@/composables/useFilterSession'
import { useAttendanceScheduleRefresh } from '@/composables/useAttendanceScheduleRefresh'
import { subscribe } from '@/utils/realtimeSocket'
import AttendanceRecordDetailPopover from './AttendanceRecordDetailPopover.vue'

defineEmits(['adjust-breakfast'])

const today = currentBusinessDate()
const queryMode = ref('day')
const selectedDay = ref(today)
const dateRange = ref([shiftBusinessDate(today, -6), today])
const page = ref(1)
const pageSize = ref(20)
const records = ref([])
const total = ref(0)
const loading = ref(false)
const error = ref('')

useFilterSession('views/schedule/components/AttendanceClockRecords.vue', {
  queryMode,
  selectedDay,
  dateRange,
  page,
  pageSize,
})

const rangeSummary = computed(() => {
  if (queryMode.value === 'range') {
    const [start, end] = Array.isArray(dateRange.value) ? dateRange.value : []
    return start && end ? `${start} 至 ${end}` : ''
  }
  return selectedDay.value || ''
})

let controller = null
let sequence = 0
let alive = true
let unsubscribeClock = null

async function load() {
  const params = buildClockQueryParams({
    queryMode: queryMode.value,
    day: selectedDay.value,
    range: dateRange.value,
    page: page.value,
    limit: pageSize.value,
  })
  if (!params) {
    records.value = []
    total.value = 0
    return
  }
  controller?.abort()
  controller = new AbortController()
  const requestId = ++sequence
  loading.value = true
  error.value = ''
  try {
    const value = await getAttendanceReport(params, false, { signal: controller.signal })
    if (alive && requestId === sequence) {
      records.value = Array.isArray(value?.records) ? value.records : []
      total.value = Number(value?.total || 0)
    }
  } catch (e) {
    if (alive && requestId === sequence && e?.code !== 'ERR_CANCELED') {
      records.value = []
      total.value = 0
      error.value = e?.detail || '读取打卡记录失败'
    }
  } finally {
    if (alive && requestId === sequence) loading.value = false
  }
}

function query() {
  page.value = 1
  load()
}

function onModeChange() {
  if (queryMode.value === 'range' && (!Array.isArray(dateRange.value) || dateRange.value.length !== 2)) {
    const current = currentBusinessDate()
    dateRange.value = [shiftBusinessDate(current, -6), current]
  }
  if (queryMode.value === 'day' && !selectedDay.value) {
    selectedDay.value = currentBusinessDate()
  }
  query()
}

function applyPreset(preset) {
  const next = presetClockDateRange(preset)
  queryMode.value = next.queryMode
  selectedDay.value = next.day
  dateRange.value = next.range
  query()
}

function reset() {
  const current = currentBusinessDate()
  queryMode.value = 'day'
  selectedDay.value = current
  dateRange.value = [shiftBusinessDate(current, -6), current]
  pageSize.value = 20
  query()
}

function onSizeChange() {
  page.value = 1
  load()
}

onMounted(() => {
  load()
  unsubscribeClock = subscribe('attendance_clock_changed', load)
  window.addEventListener('attendance-clock-changed', load)
  window.addEventListener('attendance-leave-changed', load)
  window.addEventListener('work-report-lunch-changed', load)
})

onBeforeUnmount(() => {
  alive = false
  sequence++
  controller?.abort()
  unsubscribeClock?.()
  window.removeEventListener('attendance-clock-changed', load)
  window.removeEventListener('attendance-leave-changed', load)
  window.removeEventListener('work-report-lunch-changed', load)
})

useAttendanceScheduleRefresh(load)
</script>

<style scoped>
.clock-records {
  min-width: 0;
}
.clock-records__toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}
.clock-records__date-picker {
  width: 168px;
}
.clock-records__range-picker {
  width: 260px;
  max-width: 100%;
}
.clock-records__actions,
.clock-records__shortcuts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.clock-records__actions :deep(.el-button + .el-button),
.clock-records__shortcuts :deep(.el-button + .el-button) {
  margin-left: 0;
}
.clock-records__note {
  margin: 0 0 10px;
  font-size: 12px;
  color: #64748b;
  line-height: 1.6;
}
.clock-records__alert {
  margin-bottom: 10px;
}
.clock-records__sub {
  font-size: 12px;
  color: #64748b;
  line-height: 1.4;
}
.clock-records__punch-line {
  display: flex;
  align-items: center;
  gap: 6px;
  line-height: 1.6;
}
.clock-records__pagination {
  margin-top: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
