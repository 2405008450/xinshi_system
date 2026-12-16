<template>
  <section class="missing-alerts">
    <header>
      <SectionToggleTitle :expanded="open" @toggle="open=!open"><strong>近期缺报提醒</strong></SectionToggleTitle>
      <span v-if="data">截至 {{ data.cutoff }} · {{ visible.length }} 人</span>
      <el-button v-if="ignored.length" link @click="open = true; showIgnored = !showIgnored">
        {{ showIgnored ? '返回提醒名单' : '今日已忽略（' + ignored.length + '）' }}
      </el-button>
      <el-button size="small" :loading="loading" @click="load">刷新提醒</el-button>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="open && data">
      <p>从昨天倒推本人有上班打卡的工作日，近 5 天已写 ≤ 3 次或近 22 天已写 ≤ 20 次。仅已确认报告算已写，天数不足的周期不参与判断。每人只计一次。</p>
      <p>今日忽略仅影响你在本浏览器的提醒，香港时间次日零点恢复。下方常规缺报统计不受影响。</p>
      <el-table :data="showIgnored ? ignored : visible" border max-height="420" row-key="id" empty-text="暂无符合条件的人员">
        <el-table-column label="姓名 / 部门" width="145">
          <template #default="{row}"><strong>{{ row.name }}</strong><br>{{ row.department_name }}</template>
        </el-table-column>
        <el-table-column label="符合条件" width="165">
          <template #default="{row}">
            <div v-for="a in row.alerts" :key="a.size">近 {{ a.size }} 天已写 {{ a.written }} 次</div>
          </template>
        </el-table-column>
        <el-table-column label="工作日明细（由近到远）" min-width="350">
          <template #default="{row}">
            <div class="dates">
              <span v-for="day in row.days" :key="day.date" :class="{missing: !day.written}">
                {{ day.date }} {{ day.written ? '已写' : '未写' }}
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="106">
          <template #default="{row}">
            <el-button link type="primary" @click="toggle(row.id)">{{ showIgnored ? '恢复提醒' : '今日忽略' }}</el-button>
          </template>
        </el-table-column>
      </el-table>
    </template>
  </section>
</template>

<script setup>
import SectionToggleTitle from '@/components/common/SectionToggleTitle.vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getReportMissingAlerts } from '@/api/tasks'
import { subscribe } from '@/utils/realtimeSocket'
import { businessDateTimeInputValue } from '@/utils/dateTime'

const props = defineProps({ enabled: Boolean, selected: Boolean, departmentId: String, keyword: String, senderId: String })
const open = ref(true)
const emit = defineEmits(['count'])
const data = ref(null), loading = ref(false), error = ref(''), showIgnored = ref(false)
const hidden = ref(new Set())
const visible = computed(() => (data.value?.people || []).filter(p => !hidden.value.has(p.id)))
const ignored = computed(() => (data.value?.people || []).filter(p => hidden.value.has(p.id)))
watch(visible, rows => emit('count', rows.length))
watch(ignored, rows => { if (!rows.length) showIgnored.value = false })
const storageKey = computed(() => 'report-missing-ignored:' + data.value?.viewer_id)

function restore() {
  let saved
  try { saved = JSON.parse(localStorage.getItem(storageKey.value)) } catch { /* 损坏的缓存视为空 */ }
  hidden.value = new Set(saved?.day === data.value.today && Array.isArray(saved.ids) ? saved.ids : [])
}
function toggle(id) {
  if (hidden.value.has(id)) hidden.value.delete(id)
  else hidden.value.add(id)
  try {
    localStorage.setItem(storageKey.value, JSON.stringify({ day: data.value.today, ids: [...hidden.value] }))
  } catch { /* 禁用存储时在当前页面生效 */ }
}
let controller, sequence = 0, refreshTimer, midnightTimer
async function load() {
  clearTimeout(refreshTimer)
  controller?.abort()
  const current = ++sequence
  if (!props.enabled || document.hidden) return
  controller = new AbortController()
  loading.value = true
  error.value = ''
  try {
    const result = await getReportMissingAlerts({
      department_id: props.departmentId || undefined, keyword: props.keyword || undefined,
      sender_id: props.senderId || undefined,
    }, { signal: controller.signal })
    if (current !== sequence) return
    data.value = result
    restore()
    clearTimeout(midnightTimer)
    const tomorrow = Date.parse(result.today + 'T00:00:00+08:00') + 86400000
    const delay = tomorrow - Date.now() + 500
    midnightTimer = setTimeout(load, delay > 0 ? delay : 60000)
  } catch (reason) {
    if (current === sequence && reason.code !== 'ERR_CANCELED') {
      data.value = null
      error.value = reason.detail || '读取缺报提醒失败'
    }
  } finally {
    if (current === sequence) loading.value = false
  }
}
function queueRefresh() {
  clearTimeout(refreshTimer)
  refreshTimer = setTimeout(load, 400)
}
function resume() {
  if (!props.enabled || document.hidden) return
  if (!data.value || data.value.today !== businessDateTimeInputValue().slice(0, 10)) load()
  else queueRefresh()
}
watch(() => [props.enabled, props.departmentId, props.keyword, props.senderId], () => {
  data.value = null
  showIgnored.value = false
  load()
}, { immediate: true })
function showPeople() {
  showIgnored.value = false
  open.value = true
}
defineExpose({ showPeople })
watch(() => props.selected, selected => {
  if (selected) {
    showPeople()
    load()
  }
})
const stopReports = subscribe('daily_report_updated', queueRefresh)
const stopClocks = subscribe('attendance_clock_changed', queueRefresh)
window.addEventListener('focus', resume)
document.addEventListener('visibilitychange', resume)
onBeforeUnmount(() => {
  sequence++
  controller?.abort()
  clearTimeout(refreshTimer)
  clearTimeout(midnightTimer)
  stopReports()
  stopClocks()
  window.removeEventListener('focus', resume)
  document.removeEventListener('visibilitychange', resume)
})
</script>

<style scoped>
.missing-alerts { margin-bottom: 18px; }
header, .dates { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 14px; }
header { background: #f1f5f9; padding: 10px 12px; }
p { font-size: 13px; margin: 8px 0; color: #475569; }
.dates span { white-space: nowrap; }
.missing { color: #b91c1c; font-weight: 600; }
</style>
