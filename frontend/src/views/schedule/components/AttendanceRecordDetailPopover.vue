<template>
  <el-popover title="考勤详情" trigger="click" placement="left" :width="760">
    <template #reference>
      <el-button link type="primary">查看详情</el-button>
    </template>
    <div class="attendance-detail">
      <h4>{{ row.name }} · {{ row.day }} 考勤详情</h4>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="班次时段" :span="2">{{ row.shift?.periods?.join(' / ') || '-' }}</el-descriptions-item>
        <el-descriptions-item label="迟到">{{ durationLabel(row.late_minutes) }}</el-descriptions-item>
        <el-descriptions-item label="加班净额">{{ durationLabel(row.overtime_minutes) }}</el-descriptions-item>
        <el-descriptions-item v-if="row.raw_overtime_minutes != null" label="加班原额">{{ durationLabel(row.raw_overtime_minutes) }}</el-descriptions-item>
        <el-descriptions-item label="违纪次数">{{ row.violation_count || 0 }} 次</el-descriptions-item>
      </el-descriptions>
      <template v-if="row.sessions?.length">
        <article v-for="session in row.sessions" :key="session.id" class="attendance-detail__session">
          <strong>{{ session.shift?.overtime_only ? '公司要求居家加班' : `第${session.shift?.flexible && session.segment >= 3 ? session.segment : (session.segment || 0) + 1}段` }}</strong>
          <p>{{ formatBusinessDateTime(session.check_in) }} 至 {{ formatBusinessDateTime(session.check_out) }}</p>
          <p v-if="session.shift?.flexible">本段打卡工作时长：{{ durationLabel(session.work_minutes) }}；同日合并，工作日超过8小时、周末超过7小时计加班。</p>
          <p v-for="(detail, index) in session.deduction_details" :key="index">{{ detail.reason }}：{{ detail.kind === 'deduction' ? '-' : '+' }}{{ durationLabel(detail.minutes) }}</p>
          <el-button v-if="session.check_out" link type="primary" @click="$emit('adjust-breakfast', session)">调整早餐选项</el-button>
          <p v-for="(change, index) in session.confirmations?.breakfast_adjustments || []" :key="`breakfast:${index}`">
            早餐调整：{{ change.before ? '早餐后打卡' : '早餐前打卡' }} → {{ change.after ? '早餐后打卡' : '早餐前打卡' }} · {{ change.actor_name }} · {{ formatBusinessDateTime(change.created_at) }} · {{ change.reason }}
          </p>
          <p>
            原额 {{ durationLabel(session.raw_overtime_minutes) }} − 早餐 {{ durationLabel(session.breakfast_deduction_minutes) }} − 晚餐 {{ durationLabel(session.dinner_deduction_minutes) }} − 无效时间 {{ durationLabel(session.invalid_deduction_minutes) }} = 净额 {{ durationLabel(session.overtime_minutes) }}
            <span v-if="session.overtime_minutes < 0">（从当月累计加班继续抵扣）</span>
          </p>
        </article>
      </template>
      <p v-if="row.lunch_reported_minutes">
        中午加班申报 {{ durationLabel(row.lunch_reported_minutes) }}，计入 {{ durationLabel(row.lunch_overtime_minutes) }}；原扣午休 {{ durationLabel(row.lunch_original_deducted_minutes) }} − 计回 {{ durationLabel(row.lunch_overtime_minutes) }} = 实扣 {{ durationLabel(row.lunch_deducted_minutes) }}。已声明中午确实工作，且未顺延下午上班时间。
      </p>
      <p v-for="(delay, index) in row.delay_start_requests || []" :key="`delay:${index}`">
        延迟上班申请：预计 {{ formatBusinessDateTime(delay.requested_start) }}；事由：{{ delay.reason }}；申请时间 {{ formatBusinessDateTime(delay.created_at) }}。
      </p>
      <p v-for="event in row.delay_early_leave_events || []" :key="event.id">
        {{ event.source_label }}：{{ durationLabel(event.minutes) }}；{{ event.reason }}
      </p>
      <p v-for="event in row.late_leave_events || []" :key="event.id">
        迟到折算请假：{{ durationLabel(event.minutes) }}；来源打卡 {{ event.clock_id }}；本月第{{ event.ordinal }}次，{{ event.bonus_linked ? '年终奖挂钩（待开发）' : '不追责' }}。
      </p>
      <p v-for="item in row.leaves" :key="item.id">
        请假：{{ formatBusinessDateTime(item.start_at) }} 至 {{ formatBusinessDateTime(item.end_at) }} · {{ durationLabel(item.minutes) }} · {{ item.reason }}
      </p>
    </div>
  </el-popover>
</template>

<script setup>
import { formatBusinessDateTime } from '@/utils/dateTime'
import { durationLabel } from '@/utils/attendance'

defineProps({
  row: {
    type: Object,
    required: true,
  },
})

defineEmits(['adjust-breakfast'])
</script>

<style scoped>
.attendance-detail {
  max-height: 560px;
  overflow-y: auto;
  overflow-wrap: anywhere;
}
.attendance-detail h4 {
  margin: 0 0 10px;
}
.attendance-detail__session {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #e2e8f0;
}
.attendance-detail p {
  margin: 6px 0;
  line-height: 1.6;
}
</style>
